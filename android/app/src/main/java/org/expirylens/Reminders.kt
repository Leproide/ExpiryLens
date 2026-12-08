// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.work.*
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZonedDateTime
import java.time.temporal.ChronoUnit
import java.util.concurrent.TimeUnit

class ReminderWorker(context:Context,params:WorkerParameters):Worker(context,params){
    override fun doWork():Result {
        ReminderAlarm.schedule(applicationContext)
        val store=Store(applicationContext);val synced=runCatching{store.sync()}.isSuccess
        return try{notifyDue(applicationContext,store,!synced);ReminderAlarm.schedule(applicationContext);if(synced)Result.success()else Result.retry()}finally{store.close()}
    }
    companion object {
        /** No new daily notice before this hour: the 09:00 alarm and later runs post it. */
        private const val QUIET_UNTIL=8
        fun schedule(ctx:Context){WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("expiry-check",ExistingPeriodicWorkPolicy.KEEP,PeriodicWorkRequestBuilder<ReminderWorker>(15,TimeUnit.MINUTES).build())}
        fun now(ctx:Context){WorkManager.getInstance(ctx).enqueueUniqueWork("expiry-now",ExistingWorkPolicy.APPEND_OR_REPLACE,OneTimeWorkRequestBuilder<ReminderWorker>().build())}
        private const val BASE_CHANNEL="expiry"
        private fun settings(ctx:Context)=ctx.getSharedPreferences("settings",Context.MODE_PRIVATE)
        /** The sound of a channel cannot be changed by the app once created: a new sound means a new channel. */
        fun channel(ctx:Context)=settings(ctx).getString("channelId",BASE_CHANNEL)?.takeIf{it.isNotBlank()}?:BASE_CHANNEL
        fun ensureChannel(ctx:Context){
            val id=channel(ctx);val channel=NotificationChannel(id,ctx.getString(R.string.channel_name),NotificationManager.IMPORTANCE_DEFAULT)
            if(id!=BASE_CHANNEL){
                val sound=settings(ctx).getString("channelSound","").orEmpty()
                if(sound.isEmpty())channel.setSound(null,null)
                else channel.setSound(Uri.parse(sound),AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
            }
            // On an existing channel only the name is updated: sound and the user's own settings stay.
            ctx.getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
        /**
         * Only sounds of the phone (MediaStore, or the system default from Settings) or null
         * for silence. Anything else, such as a file or another app's provider returned by a
         * third-party picker, is refused.
         */
        fun soundAllowed(scheme:String?,authority:String?)=UpdateRules.soundAllowed(scheme,authority)
        /** New channel with [uri] (null = silent), old one deleted. False when the sound is refused. */
        @Synchronized fun setSound(ctx:Context,uri:Uri?):Boolean{
            if(uri!=null && !soundAllowed(uri.scheme,uri.authority))return false
            val prefs=settings(ctx);val old=channel(ctx)
            val version=prefs.getInt("channelVersion",0)+1
            check(prefs.edit().putInt("channelVersion",version).putString("channelId","${BASE_CHANNEL}_$version")
                .putString("channelSound",uri?.toString().orEmpty()).remove("lastNotice").commit())
            ensureChannel(ctx)
            ctx.getSystemService(NotificationManager::class.java).deleteNotificationChannel(old)
            return true
        }
        fun allowed(ctx:Context):Boolean{
            val nm=ctx.getSystemService(NotificationManager::class.java)
            return (Build.VERSION.SDK_INT<33 || ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED) &&
                nm.areNotificationsEnabled() && nm.getNotificationChannel(channel(ctx))?.importance!=NotificationManager.IMPORTANCE_NONE
        }
        /** "Enough for today": no more hourly repetitions until tomorrow. */
        @Synchronized fun snooze(ctx:Context){
            settings(ctx).edit().putLong("snoozedDay",LocalDate.now().toEpochDay()).apply()
            ctx.getSystemService(NotificationManager::class.java).cancel(1)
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
            // The expiry is part of it: an edited date updates the notice.
            val signature=today.toString()+due.map{it.getString("id")+"@"+it.getString("expiry")}.sorted().joinToString(",")+stale
            val previous=store.prefs.getString("lastNotice","").orEmpty()
            val now=System.currentTimeMillis()
            val repeat=store.prefs.getBoolean("repeatHourly",true)
            val snoozed=store.prefs.getLong("snoozedDay",-1L)==today.toEpochDay()
            val action=UpdateRules.notice(previous!=signature,!previous.startsWith(today.toString()),LocalTime.now().hour,snoozed,repeat,
                now-store.prefs.getLong("lastAlert",0L),QUIET_UNTIL)
            if(action==UpdateRules.Notice.NONE)return
            val text=due.groupBy{it.getString("name")+" · "+it.getString("expiry")}.entries.joinToString("\n"){(k,v)->"${v.size}× $k"}+(if(stale)"\n"+ctx.getString(R.string.stale_note) else "")
            val intent=PendingIntent.getActivity(ctx,0,Intent(ctx,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            val builder=NotificationCompat.Builder(ctx,channel(ctx)).setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle(ctx.resources.getQuantityString(R.plurals.products_to_check,due.size,due.size)).setContentText(due.first().getString("name")).setStyle(NotificationCompat.BigTextStyle().bigText(text)).setContentIntent(intent).setAutoCancel(true)
            if(action==UpdateRules.Notice.SILENT)builder.setSilent(true)
            // Hourly repetition rings even if the notice is still shown; otherwise only once.
            else builder.setOnlyAlertOnce(!repeat)
            if(repeat && !snoozed){
                val snooze=PendingIntent.getBroadcast(ctx,3,Intent(ctx,ReminderReceiver::class.java).setAction(ReminderAlarm.ACTION_SNOOZE),
                    PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
                builder.addAction(android.R.drawable.ic_lock_idle_alarm,ctx.getString(R.string.snooze_today),snooze)
            }
            nm.notify(1,builder.build())
            val edit=store.prefs.edit().putString("lastNotice",signature)
            if(action==UpdateRules.Notice.ALERT)edit.putLong("lastAlert",now)
            edit.apply()
        }
    }
}

/**
 * Daily alarm at 09:00 (hourly while a repeating notice is open) that posts the reminder
 * from the inventory saved on the phone.
 * WorkManager jobs wait for Doze maintenance windows and, for an app that is not
 * opened for a while, the network is blocked; an alarm set with setAndAllowWhileIdle
 * still fires (even the "restricted" standby bucket gets one alarm a day) and needs
 * no exact-alarm permission. Alarms are lost on reboot, update and force stop:
 * ReminderReceiver sets it again.
 */
object ReminderAlarm {
    const val ACTION="org.expirylens.action.DAILY_REMINDER"
    const val ACTION_SNOOZE="org.expirylens.action.SNOOZE_TODAY"
    private const val HOUR=9
    private fun pending(ctx:Context)=PendingIntent.getBroadcast(ctx,2,
        Intent(ctx,ReminderReceiver::class.java).setAction(ACTION),PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    fun schedule(ctx:Context){
        // Hourly while a notice of today is open, the option is on and it was not snoozed today.
        val prefs=ctx.getSharedPreferences("settings",Context.MODE_PRIVATE);val now=ZonedDateTime.now();val today=now.toLocalDate()
        val repeating=prefs.getBoolean("remindersEnabled",true) && prefs.getBoolean("repeatHourly",true) &&
            prefs.getLong("snoozedDay",-1L)!=today.toEpochDay() && prefs.getString("lastNotice","").orEmpty().startsWith(today.toString())
        val next=UpdateRules.nextAlarm(now,HOUR,repeating,prefs.getLong("lastAlert",0L))
        ctx.getSystemService(AlarmManager::class.java).setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,next.toInstant().toEpochMilli(),pending(ctx))
    }
}

/** Not exported: receives only system broadcasts and the app's own alarm. */
class ReminderReceiver:BroadcastReceiver(){
    override fun onReceive(context:Context,intent:Intent){
        val ctx=context.applicationContext
        when(intent.action){
            ReminderAlarm.ACTION->{
                val result=goAsync()
                Thread{
                    try{
                        val store=Store(ctx)
                        try{
                            // Not synchronized since more than a day: say that the data may be old.
                            val stale=store.paired() && System.currentTimeMillis()-store.prefs.getLong("lastSync",0L)>24*3600_000L
                            runCatching{ReminderWorker.notifyDue(ctx,store,stale)}
                        }finally{store.close()}
                    }finally{
                        runCatching{ReminderAlarm.schedule(ctx);ReminderWorker.now(ctx)}
                        result.finish()
                    }
                }.start()
            }
            ReminderAlarm.ACTION_SNOOZE->{ReminderWorker.snooze(ctx);ReminderAlarm.schedule(ctx)}
            Intent.ACTION_BOOT_COMPLETED,Intent.ACTION_MY_PACKAGE_REPLACED,
            Intent.ACTION_TIMEZONE_CHANGED,Intent.ACTION_TIME_CHANGED->{
                ReminderAlarm.schedule(ctx);ReminderWorker.schedule(ctx)
            }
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
