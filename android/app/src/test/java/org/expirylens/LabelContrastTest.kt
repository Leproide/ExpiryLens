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
class LabelContrastTest {
 private val w = 240; private val h = 60
 private fun image(background:Int, ink:Int, mark:(Int,Int)->Boolean) =
    ByteArray(w*h){ i -> (if(mark(i%w,i/w)) ink else background).toByte() }
 private fun gray(out:IntArray, x:Int, y:Int) = out[y*w+x] and 255
 // A 4-pixel stroke inside a 30x30 box: thin lettering on a large flat area.
 private val stroke = { x:Int, y:Int -> x in 100..103 && y in 15..44 }

 @Test fun darkInkOnDimBackground(){
    // Most pixels are dark (a dim photo), the ink is darker still: it must stay ink.
    val out = LabelContrast.enhance(image(95, 30, stroke), w, h, LabelContrast.PLAIN)
    assertTrue(gray(out,101,30) < 100); assertTrue(gray(out,20,30) > 200)
 }
 @Test fun lightInkOnDarkLabel(){
    val out = LabelContrast.enhance(image(40, 220, stroke), w, h, LabelContrast.PLAIN)
    assertTrue(gray(out,101,30) < 100); assertTrue(gray(out,20,30) > 200)
 }
 @Test fun closingJoinsDots(){
    // 3x3 dots every 6 pixels on one row, like a dot-matrix stroke.
    val dots = image(230, 20) { x, y -> y in 29..31 && x in 60..180 && (x-60)%6 < 3 }
    val dotted = LabelContrast.enhance(dots, w, h, LabelContrast.DOTTED)
    val closed = LabelContrast.enhance(dots, w, h, LabelContrast.DOTTED_CLOSED)
    val gaps = (60..174 step 6).map { it + 4 }
    assertTrue(gaps.any { gray(dotted,it,30) > 128 })
    assertTrue(gaps.all { gray(closed,it,30) < 128 })
    assertTrue(gray(closed,20,30) > 200)
 }
 @Test(expected = IllegalArgumentException::class) fun badMode(){ LabelContrast.enhance(ByteArray(4),2,2,3) }
}
