// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens

import java.text.Normalizer
import java.time.LocalDate
import java.time.YearMonth
import java.util.Locale
object Dates {
    // Month names (IT, EN, FR, DE, ES, PT, NL). Every full name, its first three and
    // first four letters are accepted; a short form shared by two months (JUI: juin
    // and juillet) is not.
    private val monthNames = listOf(
        "GENNAIO JANUARY JANVIER JANUAR ENERO JANEIRO JANUARI",
        "FEBBRAIO FEBRUARY FEVRIER FEBRUAR FEBRERO FEVEREIRO FEBRUARI",
        "MARZO MARCH MARS MARZ MAERZ MARCO MAART",
        "APRILE APRIL AVRIL ABRIL",
        "MAGGIO MAY MAI MAYO MAIO MEI",
        "GIUGNO JUNE JUIN JUNI JUNIO JUNHO",
        "LUGLIO JULY JUILLET JULI JULIO JULHO",
        "AGOSTO AUGUST AOUT AUGUSTUS",
        "SETTEMBRE SEPTEMBER SEPTEMBRE SEPTIEMBRE SETIEMBRE SETEMBRO",
        "OTTOBRE OCTOBER OCTOBRE OKTOBER OCTUBRE OUTUBRO",
        "NOVEMBRE NOVEMBER NOVIEMBRE NOVEMBRO",
        "DICEMBRE DECEMBER DECEMBRE DEZEMBER DICIEMBRE DEZEMBRO")
    private val months: Map<String, Int> = HashMap<String, MutableSet<Int>>().also { seen ->
        monthNames.forEachIndexed { index, names ->
            for (name in names.split(' ')) for (key in setOf(name, name.take(3), name.take(4)))
                seen.getOrPut(key) { mutableSetOf() }.add(index + 1)
        }
    }.filterValues { it.size == 1 }.mapValues { it.value.first() }

    /** Month number of a word read by OCR; 0 and 1 inside a word are O and I (N0V, D1C). */
    private fun month(word: String): Int? =
        if (word.count { it in 'A'..'Z' } < 2) null else months[word.replace('0', 'O').replace('1', 'I')]

    private val marks = Regex("""\p{Mn}+""")
    private val spaces = Regex("""\p{Zs}+""")
    private val numericOcrToken = Regex("""(?<![\p{L}\d])[0-9OIL|]{1,4}(?![\p{L}\d])""")
    private val numericSeparator = Regex("""[ \t]*[.·•．/∕⁄\\‐‑–-][ \t]*""")
    // Dot-matrix glyphs that OCR often reads as letters. Only runs that already
    // contain a digit are converted, so words stay words.
    private val lookalikeRun = Regex("""(?<![\p{L}\d])[0-9OQDUIJL|ZSGTB]+(?:[ .·•．/∕⁄\\‐‑–-]{1,3}[0-9OQDUIJL|ZSGTB]+)*(?![\p{L}\d])""")
    private val lookalikeSlash = Regex("""(?<=[0-9OQDUIJLZSGTB])[X×](?=[0-9OQDUIJLZSGTB])""")
    private val lookalikeToken = Regex("""[0-9OQDUIJL|ZSGTB]+""")
    private val splitYear = Regex("""(?<=[.-])2 ?0 ?([2-9]) ?(\d)(?!\d)""")
    private const val SEPARATORS = ".·•．/∕⁄\\‐‑–-"
    /**
     * A token without digits (IL, OB) is read as a number only next to a date
     * separator (12.II.2O26, OB/2027): "IL 12 2027" keeps the article.
     */
    private fun numeric(text: String, range: IntRange): Boolean {
        if (text.substring(range).any(Char::isDigit)) return true
        var before = range.first - 1
        while (before >= 0 && text[before] == ' ') before--
        var after = range.last + 1
        while (after < text.length && text[after] == ' ') after++
        return (before >= 0 && text[before] in SEPARATORS) || (after < text.length && text[after] in SEPARATORS)
    }
    private fun lookalike(c: Char) = when (c) {
        'O', 'Q', 'D', 'U' -> '0'; 'I', 'J', 'L', '|' -> '1'; 'Z' -> '2'; 'S' -> '5'
        'G' -> '6'; 'T' -> '7'; 'B' -> '8'; else -> c
    }

    /**
     * Upper case without accents, OCR digits fixed, every date separator as "." (or
     * "-"). With [lookalikes] the dot-matrix confusions are also fixed (1Z → 12,
     * 0B → 08, a slash read as X) and a year split by a space is joined (08/20 27).
     */
    private fun normalize(line: String, lookalikes: Boolean): String {
        var s = Normalizer.normalize(line.uppercase(Locale.ROOT), Normalizer.Form.NFD)
            .replace(marks, "").replace(spaces, " ")
        s = if (lookalikes) {
            lookalikeRun.replace(lookalikeSlash.replace(s, "/")) { match ->
                val run = match.value
                if (!run.any(Char::isDigit)) run
                // A single letter is a prefix (L lot, S scadenza), not a digit.
                else lookalikeToken.replace(run) { token ->
                    if (token.value.length == 1 && !token.value[0].isDigit() || !numeric(run, token.range)) token.value
                    else token.value.map(::lookalike).joinToString("")
                }
            }
        } else {
            val text = s
            numericOcrToken.replace(text) { match ->
                // A lone L is the lot marker (L 12/2027), not a digit.
                if (match.value == "L" || !numeric(text, match.range)) match.value
                else match.value.replace('I', '1').replace('L', '1').replace('|', '1').replace('O', '0')
            }
        }
        s = numericSeparator.replace(s) { match -> if (match.value.trim() == "-") "-" else "." }
            .replace(Regex("""[ \t]+"""), " ")
        return if (lookalikes) splitYear.replace(s) { "20" + it.groupValues[1] + it.groupValues[2] } else s
    }

    fun parse(text: String, today: LocalDate = LocalDate.now()): Set<LocalDate> = labels(text, today).mapTo(linkedSetOf()) {
        if (it.length == 7) YearMonth.parse(it).atEndOfMonth() else LocalDate.parse(it)
    }

    /** Dates as yyyy-MM-dd, or yyyy-MM when the label prints only month and year. */
    fun labels(text: String, today: LocalDate = LocalDate.now()): Set<String> {
        val out = linkedSetOf<String>()
        for (lookalikes in listOf(false, true))
            scan(text.lineSequence().joinToString("\n") { normalize(it, lookalikes) }, today, out)
        return out
    }

    private const val WORD = """([A-Z01]{3,9})(?![A-Z])"""
    private val isoDate = Regex("""(?<![\d.-])(\d{4})[.-](\d{1,2})[.-](\d{1,2})(?!\d)""")
    private val dayMonthYear = Regex("""(?<![\d-])(\d{1,2})[./ -](\d{1,2})[./ -](\d{4})(?!\d)""")
    private val dayWordYear = Regex("""(?<!\d)(\d{1,2})[ .-]*$WORD[ .,-]*(\d{4}|\d{2})(?!\d)""")
    private val wordDayYear = Regex("""(?<![A-Z])$WORD[ .-]*(\d{1,2})[ .,-]+(\d{4})(?!\d)""")
    private val dayMonthShortYear = Regex("""(?<![\d-])(\d{1,2})[./ -](\d{1,2})[./ -](\d{2})(?!\d)""")
    private val compact = Regex("""(?<![A-Z])(?:EXP|SCAD|BBE|BB)[ .:]*(\d{2})(\d{2})(\d{4}|\d{2})(?!\d)""")
    private val monthYear = Regex("""(?<![\p{L}\d])(?<!\d[./ -])(\d{1,2})[./ -](\d{4})(?!\d)""")
    private val wordYear = Regex("""(?<![A-Z])$WORD[ .,-]*(\d{4})(?!\d)""")
    private val wordShortYear = Regex("""(?<![A-Z])$WORD[ .-]*(\d{2})(?!\d)(?![ .,-]*\d)""")
    // "fine 08/27", "EXP 12/27": month/two-digit year only after a keyword, also on
    // the line above, because 12/11 alone is more often a day and a month.
    private val keywordMonthShortYear = Regex("""(?<![A-Z])(?:FINE|END|EXP|BBE|BB|MHD|TMC|SCAD)(?![A-Z])[^\d]{0,24}?(\d{1,2})[.-](\d{2})(?!\d)(?![.-]\d)""")

    private fun fullYear(y: Int) = if (y < 100) 2000 + y else y
    private fun day(y: Int, m: Int, d: Int) =
        runCatching { LocalDate.of(fullYear(y), m, d) }.getOrNull()?.takeIf { it.year in 2000..2099 }?.toString()
    /** A two-digit year without a day is accepted only near the current year. */
    private fun recent(y: Int, today: LocalDate) = (2000 + y).takeIf { it in today.year - 1..today.year + 20 }
    private fun month(y: Int, m: Int) =
        runCatching { YearMonth.of(fullYear(y), m) }.getOrNull()?.takeIf { it.year in 2000..2099 }?.toString()

    /**
     * Passes from the most specific shape to the least. A full date takes its
     * characters, so a shorter reading of the same digits (1.11.12 inside
     * L.11.12.2026, 02.2028 inside 31.02.2028) is not added as well.
     */
    private fun scan(t: String, today: LocalDate, out: MutableSet<String>) {
        val taken = mutableListOf<IntRange>()
        fun pass(regex: Regex, claimInvalid: Boolean, read: (List<String>) -> String?) {
            for (match in regex.findAll(t)) {
                if (taken.any { it.first <= match.range.last && match.range.first <= it.last }) continue
                val label = read(match.groupValues.drop(1))
                if (label != null) out.add(label)
                if (label != null || claimInvalid) taken.add(match.range)
            }
        }
        pass(isoDate, true) { (y, m, d) -> day(y.toInt(), m.toInt(), d.toInt()) }
        pass(dayMonthYear, true) { (d, m, y) -> day(y.toInt(), m.toInt(), d.toInt()) }
        pass(dayWordYear, false) { (d, w, y) -> month(w)?.let { day(y.toInt(), it, d.toInt()) } }
        pass(wordDayYear, false) { (w, d, y) -> month(w)?.let { day(y.toInt(), it, d.toInt()) } }
        pass(dayMonthShortYear, true) { (d, m, y) -> day(y.toInt(), m.toInt(), d.toInt()) }
        pass(compact, true) { (d, m, y) -> day(y.toInt(), m.toInt(), d.toInt()) }
        pass(monthYear, false) { (m, y) -> month(y.toInt(), m.toInt()) }
        pass(wordYear, false) { (w, y) -> month(w)?.let { month(y.toInt(), it) } }
        pass(wordShortYear, false) { (w, y) -> month(w)?.let { n -> recent(y.toInt(), today)?.let { month(it, n) } } }
        pass(keywordMonthShortYear, false) { (m, y) -> recent(y.toInt(), today)?.let { month(it, m.toInt()) } }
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
