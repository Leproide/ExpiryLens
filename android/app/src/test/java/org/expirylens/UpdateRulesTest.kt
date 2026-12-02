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
