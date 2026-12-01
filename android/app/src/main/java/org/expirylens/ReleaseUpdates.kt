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

private const val REPO = "Leproide/ExpiryLens"
private const val PERIODIC = "github-release-check"
private fun versionParts(value: String): List<Int>? {
    if (!value.matches(Regex("""v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"""))) return null
    return value.removePrefix("v").split('.').map { it.toIntOrNull() ?: return null }
}
private fun newer(tag: String, current: String): Boolean {
    val a = versionParts(tag) ?: return false
    val b = versionParts(current) ?: return false
    return a.zip(b).firstOrNull { it.first != it.second }?.let { it.first > it.second } ?: false
}
private fun installed(ctx: Context) = ctx.packageManager.getPackageInfo(ctx.packageName,0).versionName.orEmpty()
private fun updates(ctx: Context) = ctx.getSharedPreferences("app_updates",Context.MODE_PRIVATE)
private fun apk(ctx: Context, tag: String) = File(File(ctx.filesDir,"updates"),"ExpiryLens-$tag.apk")

// Status is stored as a key and shown in the phone language.
private const val ST_UNREACHABLE = "unreachable"
private const val ST_INVALID = "invalid"
private const val ST_SIGNER = "signer"
private const val ST_CURRENT = "current"
private const val ST_DOWNLOADED = "downloaded"
private fun statusText(ctx: Context, key: String?) = ctx.getString(when (key) {
    ST_UNREACHABLE -> R.string.update_status_unreachable
    ST_INVALID -> R.string.update_status_invalid
    ST_SIGNER -> R.string.update_status_signer
    ST_CURRENT -> R.string.update_status_current
    ST_DOWNLOADED -> R.string.update_status_downloaded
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

@Composable
fun ReleasePanel(ctx: Context, prompt: Boolean=false) {
    val prefs=remember { updates(ctx) }
    var tick by remember { mutableIntStateOf(0) }
    DisposableEffect(prefs) {
        val listener=android.content.SharedPreferences.OnSharedPreferenceChangeListener { _,_ -> tick++ }
        prefs.registerOnSharedPreferenceChangeListener(listener)
        onDispose { prefs.unregisterOnSharedPreferenceChangeListener(listener) }
    }
    val ready=remember(tick) { prefs.getString("ready","").orEmpty().takeIf { newer(it,installed(ctx)) && apk(ctx,it).exists() }.orEmpty() }
    var dismissed by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    fun openInstaller() {
        try {
            if (!ctx.packageManager.canRequestPackageInstalls()) {
                ctx.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+ctx.packageName)))
                return
            }
            val uri=FileProvider.getUriForFile(ctx,ctx.packageName+".updates",apk(ctx,ready))
            ctx.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
        } catch (e: android.content.ActivityNotFoundException) { error=ctx.getString(R.string.installer_missing) }
    }
    if (prompt) {
        if (ready.isNotEmpty() && ready!=dismissed) AlertDialog(onDismissRequest={dismissed=ready},
            title={Text(stringResource(R.string.update_available_title,ready))},text={Text(error.ifEmpty { stringResource(R.string.update_available_text) })},
            confirmButton={TextButton(onClick={openInstaller()}){Text(stringResource(R.string.install))}},
            dismissButton={TextButton(onClick={dismissed=ready}){Text(stringResource(R.string.later))}})
    } else {
        Text(stringResource(R.string.version_fmt,installed(ctx)))
        Text(remember(tick){statusText(ctx,prefs.getString("status",null))})
        TextButton(onClick={AppReleaseWorker.now(ctx)}){Text(stringResource(R.string.check_updates))}
        if(ready.isNotEmpty()) TextButton(onClick={openInstaller()}){Text(stringResource(R.string.install_fmt,ready))}
        if(error.isNotEmpty()) Text(error)
    }
}

