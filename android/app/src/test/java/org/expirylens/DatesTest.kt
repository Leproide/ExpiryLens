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
class DatesTest {
 @Test fun formats(){ assertEquals(setOf(LocalDate.of(2026,12,15)),Dates.parse("EXP 15/12/26"));assertEquals(setOf(LocalDate.of(2026,12,15)),Dates.parse("15 DIC 2026"));assertTrue(Dates.parse("31/02/2026").isEmpty());assertEquals(2,Dates.parse("15/12/26 16/12/26").size) }
 @Test fun monthOnly(){
    assertEquals(setOf(LocalDate.of(2027,8,31)),Dates.parse("SCAD. 08.2027"))
    assertEquals(setOf(LocalDate.of(2028,2,29)),Dates.parse("02/2028"))
    assertEquals(setOf(LocalDate.of(2027,8,7)),Dates.parse("07.08.2027"))
    assertTrue(Dates.parse("31.02.2027").isEmpty())
 }
 @Test fun manualDate(){
    val d=LocalDate.of(2027,8,31)
    assertEquals("31082027",Dates.digits(d))
    assertEquals(d,Dates.manual("31082027"))
    assertEquals(d,Dates.manual("082027", true))
    assertNull(Dates.manual("132027",true))
    assertNull(Dates.manual("31022027"))
    assertNull(Dates.manual("3108202"))
 }
 @Test fun printedLabels(){
    for(text in listOf("12.11.2026","12 . 11 . 2026","12·11·2026","12.II.2O26"))
        assertEquals(setOf(LocalDate.of(2026,11,12)), Dates.parse(text))
    assertEquals(setOf(LocalDate.of(2026,11,11)), Dates.parse("11  11 26\n13.17 3"))
    assertEquals(setOf(LocalDate.of(2026,12,24)), Dates.parse("124  24 12 26"))
    assertTrue(Dates.parse("13.17 3\nL255820").isEmpty())
 }
 @Test fun monthOnDarkLabel(){
    for(s in listOf("09 2028 L62748","09   2028","O9 2O28","09\u00a02028"))
        assertEquals(setOf("2028-09"),Dates.labels(s))
    assertEquals(setOf("2028-09-12"),Dates.labels("12 09 2028"))
    assertTrue(Dates.labels("L09 2028").isEmpty())
    assertTrue(Dates.labels("31 02 2028").isEmpty())
 }
 private val today = LocalDate.of(2026,12,2)
 private fun read(text:String) = Dates.labels(text, today)

 @Test fun monthNames(){
    for(s in listOf("DEC 2027","dic. 2027","Dicembre 2027","déc. 2027","DEZ 2027","Dezember 2027","fine DEC 2027"))
        assertEquals(s, setOf("2027-12"), read(s))
    assertEquals(setOf("2027-11"), read("N0V 2027"))
    assertEquals(setOf("2026-10"), read("0TT 2026"))
    assertEquals(setOf("2028-03"), read("BBE MAR 28"))
    assertEquals(setOf("2027-12-15"), read("15 DEC 27"))
    assertEquals(setOf("2027-12-15"), read("DEC 15, 2027"))
    assertEquals(setOf("2027-12-15"), read("15DICEMBRE2027"))
    assertEquals(setOf("2026-12-15"), read("15 DIC 2026"))
    assertTrue(read("JUI 2027").isEmpty())
    assertTrue(read("MAR 12").isEmpty())
    assertTrue(read("FINE 2027").isEmpty())
    assertEquals(setOf("2027-12"), read("IL 12 2027"))
 }
 @Test fun dotMatrix(){
    val label = "Da consumarsi preferibilmente entro fine\n%s L"
    for(s in listOf("08/2027","O8/2O27","0B/ZOZ7","D8/2027","08/20 27","08 / 2 0 2 7","08\\2027","08∕2027"))
        assertEquals(s, setOf("2027-08"), read(label.format(s)))
    assertEquals(setOf("2026-12-11"), read("L.1Z5406 1Z:34\nC.11/1Z/2026"))
    assertEquals(setOf("2026-12-11"), read("L.125406 12:34\nC.11X12/2026"))
    assertEquals(setOf("2026-12-11"), read("S 11/12/2026"))
    assertEquals(setOf("2026-12-11"), read("L.11/12/2026"))
    assertEquals(setOf("2027-12"), read("L 12/2027"))
 }
 @Test fun lotLooksLikeDate(){
    assertEquals(setOf("2026-12-24"), read("L. 111124  24 12 26\n01  00:22"))
    assertEquals(setOf("2026-12-24"), read("L. 111124, 24 12 26"))
    assertTrue(read("L 241226").isEmpty())
 }
 @Test fun otherShapes(){
    for(s in listOf("2027-12-31","2027/12/31","2027.12.31","EXP 31122027","EXP 311227"))
        assertEquals(s, setOf("2027-12-31"), read(s))
    assertEquals(setOf("2027-12"), read("EXP 12/27"))
    assertEquals(setOf("2027-08"), read("Da consumarsi preferibilmente entro fine\n08/27"))
    assertTrue(read("BB 05/09").isEmpty())
    assertTrue(read("12/11").isEmpty())
    assertTrue(read("12.11.1999").isEmpty())
    assertEquals(setOf("2026-12-15","2027-06-15"), read("P 15/12/2026 S 15/06/2027"))
    assertEquals(setOf("2026-12-24"), read("24.12.26 12:34"))
 }
 @Test fun barcode(){assertTrue(Dates.valid("8053369400273"));assertTrue(Dates.valid("80025825"));assertFalse(Dates.valid("80025824"));assertEquals(LocalDate.of(2026,12,15),Dates.code("(01)08053369400273(17)261215")?.date)}
}
