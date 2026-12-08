// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens

import java.time.LocalDate
import java.time.ZonedDateTime

/** Pure rules for update proposals and reminders, kept apart from Android for unit tests. */
object UpdateRules {
    private val semver = Regex("""v?(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})""")
    fun versionParts(value: String): List<Int>? =
        if (!semver.matches(value)) null else value.removePrefix("v").split('.').map { it.toInt() }
    fun newer(tag: String, current: String): Boolean {
        val a = versionParts(tag) ?: return false
        val b = versionParts(current) ?: return false
        return a.zip(b).firstOrNull { it.first != it.second }?.let { it.first > it.second } ?: false
    }

    /**
     * What to propose at the opening of the app: "app" (server newer: update the app
     * from GitHub), "server" (server older than the app), "ready" (no server paired,
     * a verified release is already downloaded) or null.
     */
    fun proposal(server: String?, app: String, paired: Boolean, ready: String): String? = when {
        server != null && newer(server, app) -> "app"
        server != null && newer(app, server) -> "server"
        !paired && ready.isNotEmpty() && newer(ready, app) -> "ready"
        else -> null
    }
    /** "Tomorrow" hides the same proposal for the rest of the day it was chosen. */
    fun snoozed(key: String, today: LocalDate, snoozeKey: String?, snoozeDay: Long) =
        snoozeKey == key && snoozeDay == today.toEpochDay()

    /** Next daily reminder at [hour]:00 local time, strictly after [now]. */
    fun nextReminder(now: ZonedDateTime, hour: Int): ZonedDateTime {
        val today = now.toLocalDate().atTime(hour, 0).atZone(now.zone)
        return if (today.isAfter(now)) today else now.toLocalDate().plusDays(1).atTime(hour, 0).atZone(now.zone)
    }
    /** Notification sounds: only the phone's own (MediaStore, system default in Settings). */
    fun soundAllowed(scheme: String?, authority: String?) = scheme == "content" && authority in setOf("media", "settings")
    /** Units shown as one row: same EAN, name, expiry, location and kind. */
    fun groupKey(ean: String, name: String, expiry: String, location: String, kind: String) =
        listOf(ean, name, expiry, location, kind).joinToString("\u0000")
    enum class Notice { NONE, SILENT, ALERT }
    /**
     * What to do with the expiry notice. A changed list is posted (silently at night or
     * after "Enough for today"); the first notice of a day waits for [quietUntil]. With
     * [repeat] the same list rings again every hour between [quietUntil] and [quietFrom]
     * until the user snoozes it for the day.
     */
    fun notice(changed: Boolean, firstOfDay: Boolean, hour: Int, snoozed: Boolean, repeat: Boolean,
               sinceLastAlertMs: Long, quietUntil: Int = 8, quietFrom: Int = 22): Notice {
        val daytime = hour in quietUntil until quietFrom
        if (changed) {
            if (firstOfDay && hour < quietUntil) return Notice.NONE
            return if (snoozed || !daytime) Notice.SILENT else Notice.ALERT
        }
        return if (repeat && !snoozed && daytime && sinceLastAlertMs >= REPEAT_MS - 5 * 60_000L) Notice.ALERT else Notice.NONE
    }
    const val REPEAT_MS = 3_600_000L
    /**
     * Next reminder alarm: the daily one at [hour]:00, or earlier when the hourly
     * repetition is active: one hour after the last alert, between [quietUntil] and
     * [quietFrom] of the same day.
     */
    fun nextAlarm(now: ZonedDateTime, hour: Int, repeating: Boolean, lastAlertMs: Long,
                  quietUntil: Int = 8, quietFrom: Int = 22): ZonedDateTime {
        val daily = nextReminder(now, hour)
        if (!repeating) return daily
        val due = java.time.Instant.ofEpochMilli(lastAlertMs + REPEAT_MS).atZone(now.zone)
        val candidate = if (due.isAfter(now)) due else now.plusMinutes(1)
        return if (candidate.toLocalDate() == now.toLocalDate() && candidate.hour in quietUntil until quietFrom && candidate.isBefore(daily))
            candidate else daily
    }
    /** The first notice of a new day waits until [quietUntil]; changes during the same day do not. */
    fun quiet(hour: Int, quietUntil: Int, previousSignature: String, today: LocalDate) =
        hour < quietUntil && !previousSignature.startsWith(today.toString())
}
