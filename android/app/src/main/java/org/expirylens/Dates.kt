// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens

import java.time.LocalDate
import java.time.YearMonth
import java.util.Locale
object Dates {
    private val months = mapOf("GEN" to 1,"JAN" to 1,"FEB" to 2,"MAR" to 3,"APR" to 4,"MAG" to 5,"MAY" to 5,"GIU" to 6,"JUN" to 6,"LUG" to 7,"JUL" to 7,"AGO" to 8,"AUG" to 8,"SET" to 9,"SEP" to 9,"OTT" to 10,"OCT" to 10,"NOV" to 11,"DIC" to 12,"DEC" to 12)
    private val numericOcrToken = Regex("""(?<![\p{L}\d])[0-9OIL|]{1,4}(?![\p{L}\d])""")
    private val numericSeparator = Regex("""[ \t]*[.·•．/‐‑–-][ \t]*""")
    private fun normalize(line: String): String {
        val spaced = line.uppercase(Locale.ROOT).replace(Regex("""\p{Zs}+"""), " ")
        val digits = numericOcrToken.replace(spaced) { match ->
            match.value.replace('I','1').replace('L','1').replace('|','1').replace('O','0')
        }
        return numericSeparator.replace(digits) { match ->
            if (match.value.trim() == "-") "-" else "."
        }.replace(Regex("""[ \t]+"""), " ")
    }
    fun parse(text:String): Set<LocalDate> = labels(text).mapTo(linkedSetOf()){
        if (it.length==7) YearMonth.parse(it).atEndOfMonth() else LocalDate.parse(it)
    }
    fun labels(text:String): Set<String> {
        val out=linkedSetOf<String>(); val t=text.lineSequence().joinToString("\n", transform=::normalize)
        fun add(d:Int,m:Int,y:Int) { runCatching { LocalDate.of(if(y<100) 2000+y else y,m,d) }.getOrNull()?.let { out.add(it.toString()) } }
        Regex("(?<!\\d)(\\d{4})-(\\d{2})-(\\d{2})(?!\\d)").findAll(t).forEach { val (y,m,d)=it.destructured;add(d.toInt(),m.toInt(),y.toInt()) }
        Regex("(?<![\\d-])(\\d{1,2})[./ -](\\d{1,2})[./ -](\\d{4}|\\d{2})(?!\\d)").findAll(t).forEach { val (d,m,y)=it.destructured;add(d.toInt(),m.toInt(),y.toInt()) }
        Regex("(?<!\\d)(\\d{1,2})[ ./-]*([A-Z]{3})[ ./-]*(\\d{4}|\\d{2})(?!\\d)").findAll(t).forEach { val (d,m,y)=it.destructured; months[m]?.let { n->add(d.toInt(),n,y.toInt()) } }
        Regex("\\b(?:EXP|SCAD|BBE)\\s*[:.]?\\s*(\\d{2})(\\d{2})(\\d{2})(?!\\d)").findAll(t).forEach { val(d,m,y)=it.destructured;add(d.toInt(),m.toInt(),y.toInt()) }
        // Exclude the month/year suffix of a day/month/year, even if that date is invalid.
        Regex("""(?<![\p{L}\d])(?<!\d[./ -])(\d{1,2})[./ -](\d{4})(?!\d)""").findAll(t).forEach {
            val (month, year) = it.destructured
            runCatching { YearMonth.of(year.toInt(), month.toInt()).toString() }
                .getOrNull()?.let(out::add)
        }
        return out
    }
    private val inputFormat = java.time.format.DateTimeFormatter.ofPattern("ddMMuuuu", Locale.ITALY)
        .withResolverStyle(java.time.format.ResolverStyle.STRICT)
    fun digits(date: LocalDate) = date.format(inputFormat)
    fun manual(value: String, monthOnly: Boolean = false): LocalDate? = if (monthOnly) {
        if (!Regex("""\d{6}""").matches(value)) null else runCatching {
            YearMonth.of(value.drop(2).toInt(), value.take(2).toInt()).atEndOfMonth()
        }.getOrNull()?.takeIf { it.year > 0 }
    } else if (value.length == 8)
        runCatching { LocalDate.parse(value, inputFormat) }.getOrNull()?.takeIf { it.year > 0 } else null

    data class Code(val ean:String,val date:LocalDate?=null,val kind:String="unknown")
    fun valid(ean:String):Boolean = ean.length in listOf(8,12,13,14) && ean.all{it in '0'..'9'} && ean.reversed().mapIndexed { i,c->(c-'0')*if(i%2==0)1 else 3 }.sum()%10==0
    fun code(raw:String):Code? {
        if(valid(raw)) return Code(raw)
        // GS1 element strings with explicit AI delimiters or FNC1; fixed-length fields.
        val s=raw.removePrefix("]d2").removePrefix("]C1")
        val explicit=Regex("\\(01\\)(\\d{14})").find(s)
        var ean=explicit?.groupValues?.get(1);var expiry:String?=null;var best:String?=null
        if(ean!=null){expiry=Regex("\\(17\\)(\\d{6})").find(s)?.groupValues?.get(1);best=Regex("\\(15\\)(\\d{6})").find(s)?.groupValues?.get(1)}
        else if(s.startsWith("01") && s.length>=16){ean=s.substring(2,16);var i=16;while(i+2<=s.length){if(s[i]=='\u001d'){i++;continue};val ai=s.substring(i,i+2);i+=2;when(ai){"17","15","11","13"->{if(i+6>s.length)break;val v=s.substring(i,i+6);if(ai=="17")expiry=v;if(ai=="15")best=v;i+=6};"10","21"->{val end=s.indexOf('\u001d',i);if(end<0)break;i=end+1};else->break}}}
        else if(s.startsWith("https://")||s.startsWith("http://")){val u=runCatching{java.net.URI(s)}.getOrNull()?:return null;ean=Regex("/01/(\\d{14})(?:/|$)").find(u.path?:"")?.groupValues?.get(1);val q=u.rawQuery.orEmpty();expiry=Regex("(?:^|&)17=(\\d{6})(?:&|$)").find(q)?.groupValues?.get(1);best=Regex("(?:^|&)15=(\\d{6})(?:&|$)").find(q)?.groupValues?.get(1)}
        val gtin=ean?:return null;if(!valid(gtin))return null
        val v=expiry?:best;val date=v?.let{runCatching{val y=2000+it.substring(0,2).toInt();val m=it.substring(2,4).toInt();val d=it.substring(4,6).toInt();if(d==0 && expiry==null)YearMonth.of(y,m).atEndOfMonth() else LocalDate.of(y,m,d)}.getOrNull()}
        val normalized=gtin.takeIf{!it.startsWith("0")||it.length!=14}?:gtin.drop(1)
        return Code(normalized,date,if(expiry!=null)"expiry" else if(best!=null)"best_before" else "unknown")
    }
}
