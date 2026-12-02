// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.res.stringResource
import androidx.core.content.FileProvider
import androidx.work.*
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.time.LocalDate

private const val REPO = "Leproide/ExpiryLens"
private const val PERIODIC = "github-release-check"
private const val RELEASES_PAGE = "https://github.com/$REPO/releases/latest"
private fun versionParts(value: String) = UpdateRules.versionParts(value)
private fun newer(tag: String, current: String) = UpdateRules.newer(tag, current)
private fun installed(ctx: Context) = ctx.packageManager.getPackageInfo(ctx.packageName,0).versionName.orEmpty()
private fun updates(ctx: Context) = ctx.getSharedPreferences("app_updates",Context.MODE_PRIVATE)
private fun apk(ctx: Context, tag: String) = File(File(ctx.filesDir,"updates"),"ExpiryLens-$tag.apk")

// Status is stored as a key and shown in the phone language.
private const val ST_UNREACHABLE = "unreachable"
private const val ST_INVALID = "invalid"
private const val ST_SIGNER = "signer"
private const val ST_CURRENT = "current"
private const val ST_DOWNLOADED = "downloaded"
private const val ST_CHECKING = "checking"
private fun statusText(ctx: Context, key: String?) = ctx.getString(when (key) {
    ST_UNREACHABLE -> R.string.update_status_unreachable
    ST_INVALID -> R.string.update_status_invalid
    ST_SIGNER -> R.string.update_status_signer
    ST_CURRENT -> R.string.update_status_current
    ST_DOWNLOADED -> R.string.update_status_downloaded
    ST_CHECKING -> R.string.update_status_checking
    else -> R.string.update_status_default
})

private fun sha256Hex(data: ByteArray) = MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it) }

/** SHA-256 of the signing certificates of this app (archive == null) or of an APK file. */
@Suppress("DEPRECATION")
private fun signerDigests(ctx: Context, archive: String?): Set<String> {
    val pm = ctx.packageManager
    return runCatching {
        if (Build.VERSION.SDK_INT >= 28) {
            val flags = PackageManager.GET_SIGNING_CERTIFICATES
            val info = (if (archive == null) pm.getPackageInfo(ctx.packageName, flags) else pm.getPackageArchiveInfo(archive, flags))?.signingInfo
                ?: return@runCatching emptySet<String>()
            val signers = if (info.hasMultipleSigners()) info.apkContentsSigners else info.signingCertificateHistory
            signers.orEmpty().map { sha256Hex(it.toByteArray()) }.toSet()
        } else {
            val flags = PackageManager.GET_SIGNATURES
            val info = if (archive == null) pm.getPackageInfo(ctx.packageName, flags) else pm.getPackageArchiveInfo(archive, flags)
            info?.signatures.orEmpty().map { sha256Hex(it.toByteArray()) }.toSet()
        }
    }.getOrDefault(emptySet())
}

class AppReleaseWorker(ctx: Context, params: WorkerParameters): CoroutineWorker(ctx,params) {
    companion object {
        private val network = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
        fun schedule(ctx: Context) {
            WorkManager.getInstance(ctx).enqueueUniquePeriodicWork(PERIODIC,ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<AppReleaseWorker>(6,TimeUnit.HOURS).setConstraints(network).build())
        }
        fun now(ctx: Context) {
            WorkManager.getInstance(ctx).enqueueUniqueWork("github-release-now",ExistingWorkPolicy.KEEP,
                OneTimeWorkRequestBuilder<AppReleaseWorker>().setConstraints(network).build())
        }
        /** Download in advance only on Wi-Fi: the APK is about 75 MB. */
        fun prefetch(ctx: Context) {
            WorkManager.getInstance(ctx).enqueueUniqueWork("github-release-prefetch",ExistingWorkPolicy.KEEP,
                OneTimeWorkRequestBuilder<AppReleaseWorker>().setConstraints(
                    Constraints.Builder().setRequiredNetworkType(NetworkType.UNMETERED).build()).build())
        }
        private val mutex = kotlinx.coroutines.sync.Mutex()
    }
    private fun connection(address: String) = (URL(address).openConnection() as HttpURLConnection).apply {
        connectTimeout=15000
        readTimeout=60000
        setRequestProperty("User-Agent","ExpiryLens-Android")
    }
    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        mutex.lock()
        try {
            checkRelease()
            Result.success()
        } catch (e: java.io.IOException) {
            updates(applicationContext).edit().putString("status",ST_UNREACHABLE).apply()
            if (runAttemptCount < 3) Result.retry() else Result.failure()
        } catch (e: SecurityException) {
            updates(applicationContext).edit().putString("status",ST_SIGNER).apply()
            Result.failure()
        } catch (e: Exception) {
            updates(applicationContext).edit().putString("status",ST_INVALID).apply()
            Result.failure()
        } finally { mutex.unlock() }
    }
    private fun checkRelease() {
        val ctx=applicationContext
        val prefs=updates(ctx)
        val api=connection("https://api.github.com/repos/$REPO/releases/latest")
        val release=try { JSONObject(api.inputStream.bufferedReader().use { it.readText() }) } finally { api.disconnect() }
        val tag=release.getString("tag_name")
        require(!release.getBoolean("draft") && !release.getBoolean("prerelease") && versionParts(tag)!=null)
        if (!newer(tag,installed(ctx))) {
            prefs.edit().remove("ready").putString("status",ST_CURRENT).apply()
            File(ctx.filesDir,"updates").listFiles()?.forEach { it.delete() }
            return
        }
        val assets=release.getJSONArray("assets")
        val asset=(0 until assets.length()).map { assets.getJSONObject(it) }.single { it.getString("name")=="ExpiryLens.apk" }
        val digest=asset.getString("digest")
        val size=asset.getLong("size")
        require(digest.matches(Regex("sha256:[a-f0-9]{64}")) && size in 1..250_000_000L)
        val url="https://github.com/$REPO/releases/download/$tag/ExpiryLens.apk"
        require(asset.getString("browser_download_url").equals(url,ignoreCase=true))
        val dest=apk(ctx,tag)
        if (prefs.getString("hash","")==digest && dest.length()==size && prefs.getString("ready","")==tag) return
        prefs.edit().putString("status",ST_CHECKING).apply()
        dest.parentFile!!.mkdirs()
        val tmp=File(dest.parentFile,"release.part")
        val http=connection(url)
        try {
            val hash=MessageDigest.getInstance("SHA-256")
            var total=0L
            http.inputStream.use { input -> tmp.outputStream().use { output ->
                val buf=ByteArray(65536)
                while (true) {
                    val n=input.read(buf)
                    if (n<0) break
                    total+=n
                    require(total<=size)
                    hash.update(buf,0,n)
                    output.write(buf,0,n)
                }
            } }
            val actual=hash.digest().joinToString("") { "%02x".format(it) }
            require(total==size && digest=="sha256:$actual")
            val pkg=ctx.packageManager.getPackageArchiveInfo(tmp.path,0)
            require(pkg?.packageName==ctx.packageName && pkg.versionName==tag.removePrefix("v"))
            // Defense in depth (Android also refuses it): never offer an APK
            // that is unsigned, whose signature cannot be read, or that is
            // signed by a different certificate than the installed app.
            val downloaded=signerDigests(ctx,tmp.path)
            val mine=signerDigests(ctx,null)
            if (downloaded.isEmpty() || mine.isEmpty() || downloaded.intersect(mine).isEmpty())
                throw SecurityException("signer missing or mismatch")
            java.nio.file.Files.move(tmp.toPath(),dest.toPath(),java.nio.file.StandardCopyOption.REPLACE_EXISTING)
            prefs.edit().putString("hash",digest).putString("ready",tag).putString("status",ST_DOWNLOADED).apply()
        } finally { http.disconnect(); tmp.delete() }
    }
}

/** Version reported by the paired server on /health, or null when it cannot be read.
 * It only decides whether to propose an update: the APK always comes from the
 * GitHub release of this repository and is verified (SHA-256, package, version,
 * signing certificate) by AppReleaseWorker. */
internal fun serverVersion(ctx: Context): String? {
    val settings=ctx.getSharedPreferences("settings",Context.MODE_PRIVATE)
    val base=settings.getString("url",null)?.takeIf { settings.contains("token") } ?: return null
    return runCatching {
        val c=URL("$base/health").openConnection() as HttpURLConnection
        try {
            c.instanceFollowRedirects=false
            c.useCaches=false
            c.connectTimeout=5000
            c.readTimeout=5000
            if (c.responseCode!=200) return@runCatching null
            val body=c.inputStream.use { input ->
                val buf=ByteArray(4097)
                var n=0
                while (n<buf.size) { val read=input.read(buf,n,buf.size-n); if (read<0) break; n+=read }
                if (n>4096) return@runCatching null
                String(buf,0,n,Charsets.UTF_8)
            }
            JSONObject(body).optString("version").takeIf { !it.startsWith("v") && versionParts(it)!=null }
        } finally { c.disconnect() }
    }.getOrNull()
}

private fun openInstaller(ctx: Context, tag: String): String? = try {
    if (!ctx.packageManager.canRequestPackageInstalls()) {
        ctx.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+ctx.packageName)))
    } else {
        val uri=FileProvider.getUriForFile(ctx,ctx.packageName+".updates",apk(ctx,tag))
        ctx.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
    }
    null
} catch (e: android.content.ActivityNotFoundException) { ctx.getString(R.string.installer_missing) }

private fun openPage(ctx: Context, url: String) {
    runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(url))) }
}

/** Recomposes when AppReleaseWorker changes its state. */
@Composable
private fun releaseTick(ctx: Context): Int {
    val prefs=remember { updates(ctx) }
    var tick by remember { mutableIntStateOf(0) }
    DisposableEffect(prefs) {
        val listener=android.content.SharedPreferences.OnSharedPreferenceChangeListener { _,_ -> tick++ }
        prefs.registerOnSharedPreferenceChangeListener(listener)
        onDispose { prefs.unregisterOnSharedPreferenceChangeListener(listener) }
    }
    return tick
}

private fun readyTag(ctx: Context) =
    updates(ctx).getString("ready","").orEmpty().takeIf { newer(it,installed(ctx)) && apk(ctx,it).exists() }.orEmpty()

@Composable
fun ReleasePanel(ctx: Context) {
    val prefs=remember { updates(ctx) }
    val tick=releaseTick(ctx)
    val ready=remember(tick) { readyTag(ctx) }
    var error by remember { mutableStateOf("") }
    Text(stringResource(R.string.version_fmt,installed(ctx)))
    Text(remember(tick){statusText(ctx,prefs.getString("status",null))})
    TextButton(onClick={AppReleaseWorker.now(ctx)}){Text(stringResource(R.string.check_updates))}
    if(ready.isNotEmpty()) TextButton(onClick={error=openInstaller(ctx,ready).orEmpty()}){Text(stringResource(R.string.install_fmt,ready))}
    if(error.isNotEmpty()) Text(error)
}

/**
 * At every opening of the app: compare the version of the paired server with the app.
 * Server newer: propose the app update from GitHub. Server older: say that the server
 * needs updating. "Tomorrow" hides the same proposal until the next day. Without a
 * paired server, a release already downloaded and verified is proposed the same way.
 */
@Composable
fun UpdatePrompt(ctx: Context, resumes: Int) {
    val prefs=remember { updates(ctx) }
    val tick=releaseTick(ctx)
    var server by remember { mutableStateOf<String?>(null) }
    var checked by remember { mutableStateOf(false) }
    var hidden by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    LaunchedEffect(resumes) {
        val found=withContext(Dispatchers.IO) { serverVersion(ctx) }
        server=found
        checked=true
        if (found!=null && newer(found,installed(ctx))) AppReleaseWorker.prefetch(ctx)
    }
    if (!checked) return
    val app=installed(ctx)
    val ready=remember(tick) { readyTag(ctx) }
    val paired=ctx.getSharedPreferences("settings",Context.MODE_PRIVATE).contains("token")
    val s=server
    val kind=UpdateRules.proposal(s,app,paired,ready) ?: return
    val key="$kind|${s.orEmpty()}|$app|$ready"
    val today=LocalDate.now()
    if (key==hidden || UpdateRules.snoozed(key,today,prefs.getString("snoozeKey",null),prefs.getLong("snoozeDay",-1L))) return
    fun tomorrow() { prefs.edit().putLong("snoozeDay",today.toEpochDay()).putString("snoozeKey",key).apply(); hidden=key }
    val later: @Composable () -> Unit = { TextButton(onClick={tomorrow()}){Text(stringResource(R.string.remind_tomorrow))} }
    when (kind) {
        "server" -> AlertDialog(onDismissRequest={hidden=key},
            title={Text(stringResource(R.string.server_behind_title))},
            text={Text(stringResource(R.string.server_behind_text,s!!,app))},
            confirmButton={TextButton(onClick={hidden=key;openPage(ctx,ctx.getSharedPreferences("settings",Context.MODE_PRIVATE).getString("url","").orEmpty())}){Text(stringResource(R.string.open_console))}},
            dismissButton=later)
        "ready" -> AlertDialog(onDismissRequest={hidden=key},
            title={Text(stringResource(R.string.update_available_title,ready))},
            text={Text(error.ifEmpty { stringResource(R.string.update_available_text) })},
            confirmButton={TextButton(onClick={error=openInstaller(ctx,ready).orEmpty()}){Text(stringResource(R.string.install))}},
            dismissButton=later)
        else -> {
            val status=remember(tick) { prefs.getString("status",null) }
            val detail=when {
                error.isNotEmpty() -> error
                ready.isNotEmpty() -> stringResource(R.string.update_available_text)
                status==ST_CHECKING -> stringResource(R.string.update_status_checking)
                status==ST_CURRENT -> stringResource(R.string.update_not_on_github)
                status==ST_UNREACHABLE || status==ST_INVALID || status==ST_SIGNER -> statusText(ctx,status)
                else -> ""
            }
            AlertDialog(onDismissRequest={hidden=key},
                title={Text(stringResource(R.string.app_behind_title))},
                text={Text(stringResource(R.string.app_behind_text,s!!,app)+(if(detail.isEmpty()) "" else "\n\n"+detail))},
                confirmButton={
                    androidx.compose.foundation.layout.Row {
                        if (ready.isEmpty() && (status==ST_CURRENT || status==ST_UNREACHABLE || status==ST_INVALID || status==ST_SIGNER))
                            TextButton(onClick={openPage(ctx,RELEASES_PAGE)}){Text(stringResource(R.string.open_github))}
                        // Unique work with KEEP: tapping again while a check runs does not start a second download.
                        if (ready.isNotEmpty()) TextButton(onClick={error=openInstaller(ctx,ready).orEmpty()}){Text(stringResource(R.string.install_fmt,ready))}
                        else TextButton(onClick={error="";AppReleaseWorker.now(ctx)}){Text(stringResource(R.string.update_now))}
                    }
                },
                dismissButton=later)
        }
    }
}
