// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

class Store(val ctx:Context):SQLiteOpenHelper(ctx,"expiry.db",null,2) {
    val prefs=ctx.getSharedPreferences("settings",Context.MODE_PRIVATE)
    override fun onCreate(db:SQLiteDatabase){db.execSQL("CREATE TABLE items(id TEXT PRIMARY KEY, payload TEXT NOT NULL)");db.execSQL("CREATE TABLE pending(id TEXT PRIMARY KEY, payload TEXT NOT NULL)");db.execSQL("CREATE TABLE catalog(ean TEXT PRIMARY KEY, name TEXT NOT NULL)");db.execSQL("CREATE TABLE custom_products(ean TEXT PRIMARY KEY,name TEXT NOT NULL)")}
    override fun onUpgrade(db:SQLiteDatabase,old:Int,new:Int) { if(old<2)db.execSQL("CREATE TABLE IF NOT EXISTS custom_products(ean TEXT PRIMARY KEY,name TEXT NOT NULL)") }
    fun items():List<JSONObject> = synchronized(lock){readableDatabase.rawQuery("SELECT payload FROM items",null).use{c->buildList{while(c.moveToNext())add(JSONObject(c.getString(0)))}}.sortedBy{it.getString("expiry")}}
    fun catalogMode() = catalogMode(ctx)
    private fun findName(db:SQLiteDatabase, table:String, ean:String):String? =
        db.rawQuery("SELECT name FROM $table WHERE ean=?",arrayOf(ean)).use{if(it.moveToFirst())it.getString(0) else null}
    private fun localName(ean:String,mode:String):String? = synchronized(lock){
        findName(readableDatabase,"custom_products",ean) ?: (if(mode!="server" && prefs.getString("catalogInstalledScope",null)==mode)
            runCatching { SQLiteDatabase.openDatabase(java.io.File(ctx.filesDir,"catalog.sqlite").path,null,SQLiteDatabase.OPEN_READONLY).use{findName(it,"products",ean)} }.getOrNull()
            else null) ?: findName(readableDatabase,"catalog",ean)
    }
    fun saveProduct(ean:String,name:String)=synchronized(lock){
        require(Dates.valid(ean)&&name.isNotBlank()&&name.length<=300)
        val d=writableDatabase;d.beginTransaction();try{putProduct(d,ean,name.trim());if(paired())queueProduct(d,ean,name.trim());d.setTransactionSuccessful()}finally{d.endTransaction()}
    }
    private fun putProduct(d:SQLiteDatabase,ean:String,name:String){d.execSQL("INSERT OR REPLACE INTO custom_products VALUES(?,?)",arrayOf(ean,name))}
    private fun queueProduct(d:SQLiteDatabase,ean:String,name:String){val op=JSONObject().put("id",UUID.randomUUID().toString()).put("action","product").put("item_id",ean).put("product",JSONObject().put("ean",ean).put("name",name));d.execSQL("INSERT INTO pending VALUES(?,?)",arrayOf(op.getString("id"),op.toString()))}
    fun remember(ean:String,name:String){if(ean.isNotBlank())synchronized(lock){writableDatabase.execSQL("INSERT OR REPLACE INTO catalog VALUES(?,?)",arrayOf(ean,name))}}
    fun importCatalog(input:java.io.InputStream):Int = synchronized(lock){val d=writableDatabase;var n=0;d.beginTransaction();try{input.bufferedReader().useLines{lines->lines.forEach{line->val s=line.split('\t',limit=2);if(s.size==2&&Dates.valid(s[0])&&s[1].isNotBlank()){d.execSQL("INSERT OR IGNORE INTO catalog VALUES(?,?)",arrayOf(s[0],s[1].take(300)));n++}}};d.setTransactionSuccessful()}finally{d.endTransaction()};n}
    fun paired()=prefs.contains("token")
    private fun queue(d:SQLiteDatabase,action:String,id:String,item:JSONObject?=null){val op=JSONObject().put("id",UUID.randomUUID().toString()).put("action",action).put("item_id",id);if(item!=null)op.put("item",item);d.execSQL("INSERT INTO pending VALUES(?,?)",arrayOf(op.getString("id"),op.toString()))}
    fun add(ean:String,name:String,expiry:String,location:String,kind:String,qty:Int,custom:Boolean=false)=synchronized(lock){val d=writableDatabase;d.beginTransaction();try{if(custom&&Dates.valid(ean)){putProduct(d,ean,name);if(paired())queueProduct(d,ean,name)};repeat(qty){val id=UUID.randomUUID().toString();val i=JSONObject().put("id",id).put("ean",ean).put("name",name).put("expiry",expiry).put("location",location).put("kind",kind);d.execSQL("INSERT INTO items VALUES(?,?)",arrayOf(id,i.toString()));if(paired())queue(d,"add",id,i)};d.setTransactionSuccessful()}finally{d.endTransaction()};remember(ean,name)}
    fun remove(id:String)=synchronized(lock){val d=writableDatabase;d.beginTransaction();try{d.execSQL("DELETE FROM items WHERE id=?",arrayOf(id));if(paired())queue(d,"delete",id);d.setTransactionSuccessful()}finally{d.endTransaction()}}
    fun pair(payload:String,name:String)=synchronized(lock){check(!paired()){ ctx.getString(R.string.already_paired) };val p=JSONObject(payload);val url=p.getString("url").trimEnd('/');val parsed=URL(url);require(parsed.protocol=="https" || (parsed.protocol=="http" && isPrivate(parsed.host))){ctx.getString(R.string.https_required)};require(parsed.userInfo==null && parsed.query==null && parsed.ref==null);val response=request(url,"/api/pair",JSONObject().put("code",p.getString("code")).put("name",name),null);val d=writableDatabase;d.beginTransaction();try{for(i in items())queue(d,"add",i.getString("id"),i);d.rawQuery("SELECT ean,name FROM custom_products",null).use{while(it.moveToNext())queueProduct(d,it.getString(0),it.getString(1))};check(prefs.edit().putString("url",url).putString("token",response.getString("token")).commit());d.setTransactionSuccessful()}finally{d.endTransaction()}}
    private fun isPrivate(h:String):Boolean {if(h.endsWith(".local")||h=="localhost")return true;val parts=h.split('.');if(parts.size!=4||parts.any{it.toIntOrNull()==null})return false;val p=parts.map{it.toInt()};return p.size==4&&p.all{it in 0..255}&&(p[0]==10||p[0]==127||(p[0]==192&&p[1]==168)||(p[0]==172&&p[1] in 16..31))}
    data class ProductLookup(val name:String?=null,val state:String="missing")
    private class HttpError(val status:Int,message:String):Exception(message)
    fun resolveProduct(ean:String):ProductLookup {
        require(Dates.valid(ean))
        val mode=catalogMode()
        if(mode!="server")localName(ean,mode)?.let{return ProductLookup(it,"local")}
        fun offline()=localName(ean,mode)?.let{ProductLookup(it,"local")} ?: ProductLookup(state="offline")
        if(!paired())return offline()
        val base=prefs.getString("url","")!!;val token=prefs.getString("token",null)
        return try {
            val name=request(base,"/api/catalog/$ean",null,token).getString("name")
            remember(ean,name);ProductLookup(name,"server")
        } catch(e:HttpError) {
            when(e.status){
                401,403->ProductLookup(state="unauthorized")
                404->try {
                    synchronized(lock){findName(readableDatabase,"custom_products",ean)}?.let{return ProductLookup(it,"local")}
                    val info=request(base,"/api/catalog-info?scope=world",null,token)
                    ProductLookup(state=if(info.isNull("version"))"preparing" else "missing")
                }catch(other:HttpError){if(other.status in listOf(401,403))ProductLookup(state="unauthorized") else offline()}catch(other:Exception){offline()}
                else->offline()
            }
        }catch(e:Exception){offline()}
    }
    fun sync()=synchronized(lock){if(!paired())return@synchronized;val d=writableDatabase;val ops=JSONArray();d.rawQuery("SELECT payload FROM pending ORDER BY rowid LIMIT 500",null).use{while(it.moveToNext())ops.put(JSONObject(it.getString(0)))}
        val response=try{request(prefs.getString("url","")!!,"/api/sync",JSONObject().put("ops",ops),prefs.getString("token",null))}catch(e:HttpError){
            // A server rolled back to a version without "update" refuses the whole batch:
            // drop the queued edits so additions and removals are not blocked forever.
            if(e.status==422 && dropUpdates(d))throw IllegalStateException(ctx.getString(R.string.edit_dropped))
            throw e
        }
        prefs.edit().putStringSet("serverFeatures",response.optJSONArray("features")?.let{f->(0 until f.length()).map{f.getString(it)}.toSet()}?:emptySet()).apply()
        val ack=response.getJSONArray("acked");val snapshot=response.getJSONArray("items");val products=response.optJSONArray("products");d.beginTransaction();try{for(i in 0 until ack.length())d.execSQL("DELETE FROM pending WHERE id=?",arrayOf(ack.getString(i)));if(products!=null){d.execSQL("DELETE FROM custom_products");for(i in 0 until products.length()){val p=products.getJSONObject(i);putProduct(d,p.getString("ean"),p.getString("name"))}};d.execSQL("DELETE FROM items");for(i in 0 until snapshot.length()){val item=snapshot.getJSONObject(i);d.execSQL("INSERT INTO items VALUES(?,?)",arrayOf(item.getString("id"),item.toString()));if(item.getString("ean").isNotBlank())d.execSQL("INSERT OR IGNORE INTO catalog VALUES(?,?)",arrayOf(item.getString("ean"),item.getString("name")))};response.optJSONArray("removed_products")?.let{removed->for(i in 0 until removed.length())d.execSQL("DELETE FROM catalog WHERE ean=?",arrayOf(removed.getString(i)))}
        // Operations not yet acknowledged are applied again on top of the server snapshot,
        // with the same meaning they have on the server.
        d.rawQuery("SELECT payload FROM pending ORDER BY rowid",null).use{while(it.moveToNext()){val op=JSONObject(it.getString(0));when(op.getString("action")){
            "add"->{val item=op.getJSONObject("item");d.execSQL("INSERT OR IGNORE INTO items VALUES(?,?)",arrayOf(item.getString("id"),item.toString()))}
            "update"->{val item=op.getJSONObject("item");applyUpdate(d,item.getString("id"),item.getString("expiry"),item.getString("location"))}
            "product"->{val p=op.getJSONObject("product");putProduct(d,p.getString("ean"),p.getString("name"))}
            else->d.execSQL("DELETE FROM items WHERE id=?",arrayOf(op.getString("item_id")))
        }}};d.setTransactionSuccessful()}finally{d.endTransaction()};prefs.edit().putLong("lastSync",System.currentTimeMillis()).apply()}
    private fun dropUpdates(d:SQLiteDatabase):Boolean{
        val ids=d.rawQuery("SELECT id,payload FROM pending",null).use{buildList{while(it.moveToNext())if(runCatching{JSONObject(it.getString(1)).getString("action")}.getOrNull()=="update")add(it.getString(0))}}
        if(ids.isEmpty())return false
        d.beginTransaction();try{ids.forEach{d.execSQL("DELETE FROM pending WHERE id=?",arrayOf(it))};d.setTransactionSuccessful()}finally{d.endTransaction()}
        prefs.edit().putStringSet("serverFeatures",emptySet()).apply()
        return true
    }
    /** Only expiry and location change, as on the server; a removed item stays removed. */
    private fun applyUpdate(d:SQLiteDatabase,id:String,expiry:String,location:String){
        val current=d.rawQuery("SELECT payload FROM items WHERE id=?",arrayOf(id)).use{if(it.moveToNext())JSONObject(it.getString(0)) else null}?:return
        d.execSQL("UPDATE items SET payload=? WHERE id=?",arrayOf(current.put("expiry",expiry).put("location",location).toString(),id))
    }
    /** Editing is possible offline, or with a server that accepts "update" (0.9.6+). */
    fun canEdit()=!paired() || prefs.getStringSet("serverFeatures",emptySet()).orEmpty().contains("update")
    /**
     * Change the units of one product group (same EAN, name, expiry, location and kind as
     * [seen], the group the user opened): new expiry and location for all, and [qty] units.
     * The group is read again inside the transaction, so units removed or changed meanwhile
     * by a synchronization are not touched; if none is left the edit is refused.
     */
    fun edit(seen:JSONObject,ids:List<String>,expiry:String,location:String,qty:Int)=synchronized(lock){
        require(qty in 1..100 && location.length<=100 && ids.size in 1..1000)
        java.time.LocalDate.parse(expiry)
        check(canEdit()){ctx.getString(R.string.edit_needs_server)}
        val d=writableDatabase;d.beginTransaction();try{
            val key=groupKey(seen)
            val current=ids.distinct().mapNotNull{id->d.rawQuery("SELECT payload FROM items WHERE id=?",arrayOf(id)).use{c->if(c.moveToNext())JSONObject(c.getString(0)) else null}}.filter{groupKey(it)==key}
            check(current.isNotEmpty()){ctx.getString(R.string.edit_gone)}
            val changed=current.first().getString("expiry")!=expiry || current.first().optString("location")!=location
            current.take(qty).forEach{i->if(changed){i.put("expiry",expiry).put("location",location);d.execSQL("UPDATE items SET payload=? WHERE id=?",arrayOf(i.toString(),i.getString("id")));if(paired())queue(d,"update",i.getString("id"),i)}}
            current.drop(qty).forEach{i->d.execSQL("DELETE FROM items WHERE id=?",arrayOf(i.getString("id")));if(paired())queue(d,"delete",i.getString("id"))}
            repeat(qty-current.size){val id=UUID.randomUUID().toString();val i=JSONObject().put("id",id).put("ean",seen.getString("ean")).put("name",seen.getString("name")).put("expiry",expiry).put("location",location).put("kind",seen.getString("kind"));d.execSQL("INSERT INTO items VALUES(?,?)",arrayOf(id,i.toString()));if(paired())queue(d,"add",id,i)}
            d.setTransactionSuccessful()
        }finally{d.endTransaction()}
    }
    fun refreshCatalog()=synchronized(catalogLock){
        if(!paired())return@synchronized
        val base=prefs.getString("url","")!!;val token=prefs.getString("token",null)!!
        val mode=catalogMode();if(mode=="server")return@synchronized
        val info=request(base,"/api/catalog-info?scope=$mode",null,token);if(info.isNull("version"))error(ctx.getString(R.string.catalog_not_ready))
        val version=mode+":"+info.getString("version");val target=java.io.File(ctx.filesDir,"catalog.sqlite")
        if(target.exists()&&prefs.getString("catalogVersion","")==version)return@synchronized
        val size=info.getLong("size");check(size>0&&ctx.filesDir.usableSpace>size+10*1024*1024){ctx.getString(R.string.no_space)}
        val temp=java.io.File(ctx.filesDir,"catalog-download.tmp");val c=URL(base+"/api/catalog-download?scope=$mode").openConnection() as HttpURLConnection
        try{c.instanceFollowRedirects=false;c.connectTimeout=5000;c.readTimeout=30000;c.setRequestProperty("Authorization","Bearer $token");check(c.responseCode==200)
            val received=mode+":"+(c.getHeaderField("X-Catalog-Version")?:error(ctx.getString(R.string.missing_catalog_version)));val expected=c.contentLengthLong;check(expected>0&&ctx.filesDir.usableSpace>expected+10*1024*1024)
            c.inputStream.use{input->temp.outputStream().use{out->
                val buffer=ByteArray(65536)
                while(true){
                    if(catalogMode()!=mode)return@synchronized
                    val n=input.read(buffer);if(n<0)break
                    out.write(buffer,0,n)
                }
            }};check(temp.length()==expected){ctx.getString(R.string.download_incomplete)}
            SQLiteDatabase.openDatabase(temp.path,null,SQLiteDatabase.OPEN_READONLY).use{d->d.rawQuery("SELECT ean,name FROM products LIMIT 1",null).use{it.moveToFirst()};d.rawQuery("PRAGMA quick_check",null).use{check(it.moveToFirst()&&it.getString(0)=="ok")}}
            if(catalogMode()!=mode)return@synchronized
            synchronized(lock){java.nio.file.Files.move(temp.toPath(),target.toPath(),java.nio.file.StandardCopyOption.ATOMIC_MOVE,java.nio.file.StandardCopyOption.REPLACE_EXISTING);prefs.edit().putString("catalogVersion",received).putString("catalogInstalledScope",mode).apply()}
        }finally{c.disconnect();temp.delete()}
    }
    private fun request(base:String,path:String,data:JSONObject?,token:String?):JSONObject {val c=URL(base+path).openConnection() as HttpURLConnection;try{c.instanceFollowRedirects=false;c.connectTimeout=5000;c.readTimeout=10000;if(token!=null)c.setRequestProperty("Authorization","Bearer $token");c.setRequestProperty("Accept-Language",java.util.Locale.getDefault().toLanguageTag());if(data!=null){c.requestMethod="POST";c.doOutput=true;c.setRequestProperty("Content-Type","application/json");c.outputStream.use{it.write(data.toString().toByteArray())}};val status=c.responseCode;if(status !in 200..299){val detail=runCatching{JSONObject(c.errorStream?.bufferedReader()?.use{it.readText()}.orEmpty()).optString("detail")}.getOrNull().orEmpty();throw HttpError(status,"HTTP $status${if(detail.isNotBlank()) ": $detail" else ""}")};return JSONObject(c.inputStream.bufferedReader().use{it.readText()})}finally{c.disconnect()}}
    companion object {
        /** Units of the same product shown as one row: same EAN, name, expiry, location and kind. */
        fun groupKey(i:JSONObject)=UpdateRules.groupKey(i.optString("ean"),i.optString("name"),i.optString("expiry"),i.optString("location"),i.optString("kind"))
        fun catalogMode(ctx:Context):String {
            val saved=ctx.getSharedPreferences("settings",Context.MODE_PRIVATE).getString("catalogScope",null)
            return when(saved){"regional","world"->saved;else->"server"}
        }
        private val lock=Any();private val catalogLock=Any()}
}
