// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens
import org.junit.Test
import org.junit.Assert.*
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZonedDateTime
class UpdateRulesTest {
 @Test fun versions(){
    assertTrue(UpdateRules.newer("0.10.0","0.9.5")); assertTrue(UpdateRules.newer("v1.0.0","0.9.9"))
    assertFalse(UpdateRules.newer("0.9.5","0.9.5")); assertFalse(UpdateRules.newer("0.9.4","0.9.5"))
    for(bad in listOf("","0.9","0.9.5-rc1","01.2.3","0.9.5\n","9999999999.0.0","<b>1.0.0</b>")) assertNull(bad,UpdateRules.versionParts(bad))
    assertFalse(UpdateRules.newer("garbage","0.9.5"))
 }
 @Test fun proposals(){
    assertEquals("app",UpdateRules.proposal("0.9.6","0.9.5",true,""))
    assertEquals("server",UpdateRules.proposal("0.9.4","0.9.5",true,""))
    assertNull(UpdateRules.proposal("0.9.5","0.9.5",true,"0.9.6"))   // paired: only the server decides
    assertNull(UpdateRules.proposal(null,"0.9.5",true,"0.9.6"))      // server unreachable: nothing
    assertEquals("ready",UpdateRules.proposal(null,"0.9.5",false,"0.9.6"))
    assertNull(UpdateRules.proposal(null,"0.9.5",false,"0.9.5"))
    assertNull(UpdateRules.proposal("not a version","0.9.5",true,""))
 }
 @Test fun snooze(){
    val day=LocalDate.of(2026,12,2)
    assertTrue(UpdateRules.snoozed("app|0.9.6|0.9.5|",day,"app|0.9.6|0.9.5|",day.toEpochDay()))
    assertFalse(UpdateRules.snoozed("app|0.9.6|0.9.5|",day.plusDays(1),"app|0.9.6|0.9.5|",day.toEpochDay()))
    assertFalse(UpdateRules.snoozed("app|0.9.7|0.9.5|",day,"app|0.9.6|0.9.5|",day.toEpochDay()))
 }
 @Test fun sounds(){
    assertTrue(UpdateRules.soundAllowed("content","media"))
    assertTrue(UpdateRules.soundAllowed("content","settings"))
    for((scheme,authority) in listOf("file" to "","content" to "org.expirylens.updates","content" to "com.evil.provider","http" to "media",null to null))
        assertFalse(UpdateRules.soundAllowed(scheme,authority))
 }
 @Test fun groups(){
    val a=UpdateRules.groupKey("80025825","Panna","2026-12-15","Frigo","expiry")
    assertEquals(a,UpdateRules.groupKey("80025825","Panna","2026-12-15","Frigo","expiry"))
    assertNotEquals(a,UpdateRules.groupKey("80025825","Panna","2026-12-16","Frigo","expiry"))
    // The separator cannot be confused with the values.
    assertNotEquals(UpdateRules.groupKey("a","b c","","",""),UpdateRules.groupKey("a b","c","","",""))
 }
 @Test fun hourlyNotice(){
    val hour=3_600_000L
    assertEquals(UpdateRules.Notice.ALERT,UpdateRules.notice(true,true,9,false,true,0))          // first notice of the morning
    assertEquals(UpdateRules.Notice.NONE,UpdateRules.notice(true,true,6,false,true,0))           // too early
    assertEquals(UpdateRules.Notice.SILENT,UpdateRules.notice(true,false,23,false,true,hour))    // changed at night: no sound
    assertEquals(UpdateRules.Notice.SILENT,UpdateRules.notice(true,false,15,true,true,hour))     // changed after "enough for today"
    assertEquals(UpdateRules.Notice.ALERT,UpdateRules.notice(false,false,15,false,true,hour))    // same list, one hour later
    assertEquals(UpdateRules.Notice.NONE,UpdateRules.notice(false,false,15,false,true,20*60_000L))
    assertEquals(UpdateRules.Notice.NONE,UpdateRules.notice(false,false,15,true,true,hour))      // snoozed today
    assertEquals(UpdateRules.Notice.NONE,UpdateRules.notice(false,false,15,false,false,hour))    // option off
    assertEquals(UpdateRules.Notice.NONE,UpdateRules.notice(false,false,22,false,true,hour))     // night
    val rome=ZoneId.of("Europe/Rome");val now=ZonedDateTime.of(2026,12,8,10,30,0,0,rome)
    val last=now.minusMinutes(20).toInstant().toEpochMilli()
    assertEquals(now.plusMinutes(40),UpdateRules.nextAlarm(now,9,true,last))
    assertEquals(now.plusMinutes(1),UpdateRules.nextAlarm(now,9,true,now.minusHours(3).toInstant().toEpochMilli()))
    assertEquals(ZonedDateTime.of(2026,12,9,9,0,0,0,rome),UpdateRules.nextAlarm(now,9,false,last))
    val late=ZonedDateTime.of(2026,12,8,21,30,0,0,rome)
    assertEquals(ZonedDateTime.of(2026,12,9,9,0,0,0,rome),UpdateRules.nextAlarm(late,9,true,late.minusMinutes(10).toInstant().toEpochMilli()))
 }
 @Test fun reminderTimes(){
    val rome=ZoneId.of("Europe/Rome")
    assertEquals(ZonedDateTime.of(2026,12,2,9,0,0,0,rome),UpdateRules.nextReminder(ZonedDateTime.of(2026,12,2,8,59,0,0,rome),9))
    assertEquals(ZonedDateTime.of(2026,12,3,9,0,0,0,rome),UpdateRules.nextReminder(ZonedDateTime.of(2026,12,2,9,0,0,0,rome),9))
    // Daylight saving change: still 09:00 local.
    assertEquals(9,UpdateRules.nextReminder(ZonedDateTime.of(2027,3,27,10,0,0,0,rome),9).hour)
    val day=LocalDate.of(2026,12,2)
    assertTrue(UpdateRules.quiet(3,8,"2026-12-01a,b",day)); assertFalse(UpdateRules.quiet(3,8,"2026-12-02a",day)); assertFalse(UpdateRules.quiet(9,8,"",day))
 }
}
