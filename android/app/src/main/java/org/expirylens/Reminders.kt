// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.work.*
import java.time.LocalDate
import java.time.temporal.ChronoUnit
import java.util.concurrent.TimeUnit

class ReminderWorker(context:Context,params:WorkerParameters):Worker(context,params){
    override fun doWork():Result {
        val store=Store(applicationContext);val synced=runCatching{store.sync()}.isSuccess
        return try{notifyDue(applicationContext,store,!synced);if(synced)Result.success()else Result.retry()}finally{store.close()}
    }
    companion object {
        fun schedule(ctx:Context){WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("expiry-check",ExistingPeriodicWorkPolicy.KEEP,PeriodicWorkRequestBuilder<ReminderWorker>(15,TimeUnit.MINUTES).build())}
        fun now(ctx:Context){WorkManager.getInstance(ctx).enqueueUniqueWork("expiry-now",ExistingWorkPolicy.APPEND_OR_REPLACE,OneTimeWorkRequestBuilder<ReminderWorker>().build())}
        fun ensureChannel(ctx:Context){
            ctx.getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel("expiry",ctx.getString(R.string.channel_name),NotificationManager.IMPORTANCE_DEFAULT))
        }
        fun allowed(ctx:Context):Boolean{
            val nm=ctx.getSystemService(NotificationManager::class.java)
            return (Build.VERSION.SDK_INT<33 || ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED) &&
                nm.areNotificationsEnabled() && nm.getNotificationChannel("expiry")?.importance!=NotificationManager.IMPORTANCE_NONE
        }
        @Synchronized fun disable(ctx:Context,store:Store){
            store.prefs.edit().putBoolean("remindersEnabled",false).remove("lastNotice").apply()
            ctx.getSystemService(NotificationManager::class.java).cancel(1)
        }
        @Synchronized fun notifyDue(ctx:Context,store:Store,stale:Boolean){
            if(!store.prefs.getBoolean("remindersEnabled",true))return
            ensureChannel(ctx)
            if(!allowed(ctx))return
            val nm=ctx.getSystemService(NotificationManager::class.java)
            val today=LocalDate.now();val days=store.prefs.getInt("days",3)
            val due=store.items().filter{ChronoUnit.DAYS.between(today,LocalDate.parse(it.getString("expiry")))<=days}
            if(due.isEmpty()){nm.cancel(1);store.prefs.edit().remove("lastNotice").apply();return}
            val signature=today.toString()+due.map{it.getString("id")}.sorted().joinToString(",")+stale
            if(store.prefs.getString("lastNotice","")==signature)return
            val text=due.groupBy{it.getString("name")+" · "+it.getString("expiry")}.entries.joinToString("\n"){(k,v)->"${v.size}× $k"}+(if(stale)"\n"+ctx.getString(R.string.stale_note) else "")
            val intent=PendingIntent.getActivity(ctx,0,Intent(ctx,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            nm.notify(1,NotificationCompat.Builder(ctx,"expiry").setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle(ctx.resources.getQuantityString(R.plurals.products_to_check,due.size,due.size)).setContentText(due.first().getString("name")).setStyle(NotificationCompat.BigTextStyle().bigText(text)).setContentIntent(intent).setAutoCancel(true).build());store.prefs.edit().putString("lastNotice",signature).apply()
        }
    }
}

// Separate catalog work: large downloads must not delay inventory synchronization or reminders.
class CatalogWorker(context:Context,params:WorkerParameters):Worker(context,params){
    override fun doWork():Result {
        val store=Store(applicationContext)
        return try{store.refreshCatalog();Result.success()}catch(e:Exception){Result.retry()}finally{store.close()}
    }
    companion object {
        private val constraints=Constraints.Builder().setRequiredNetworkType(NetworkType.UNMETERED).build()
        fun schedule(ctx:Context){
            if(Store.catalogMode(ctx)=="server"){
                WorkManager.getInstance(ctx).cancelUniqueWork("catalog-refresh")
                WorkManager.getInstance(ctx).cancelUniqueWork("catalog-now")
                return
            }
            WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("catalog-refresh",ExistingPeriodicWorkPolicy.KEEP,PeriodicWorkRequestBuilder<CatalogWorker>(12,TimeUnit.HOURS).setConstraints(constraints).build())}
        fun now(ctx:Context){if(Store.catalogMode(ctx)=="server")return;WorkManager.getInstance(ctx).enqueueUniqueWork("catalog-now",ExistingWorkPolicy.KEEP,OneTimeWorkRequestBuilder<CatalogWorker>().setConstraints(constraints).build())}
    }
}
