// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens

import android.view.ViewGroup
import android.graphics.Bitmap
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.layout.boundsInRoot
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.camera.core.*
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import java.util.concurrent.atomic.AtomicBoolean

/** [mode] is one of LabelContrast.PLAIN, DOTTED, DOTTED_CLOSED; the ink polarity is chosen there. */
private fun labelBitmap(source:Bitmap,mode:Int):Bitmap {
    val w=source.width;val h=source.height
    val rgb=IntArray(w*h)
    source.getPixels(rgb,0,w,0,0,w,h)
    val pixels=ByteArray(rgb.size){i->
        val c=rgb[i]
        (((c ushr 16 and 255)*77+(c ushr 8 and 255)*150+(c and 255)*29) ushr 8).toByte()
    }
    val margin=16
    val boosted=Bitmap.createBitmap(w+2*margin,h+2*margin,Bitmap.Config.ARGB_8888)
    boosted.eraseColor(android.graphics.Color.WHITE)
    boosted.setPixels(LabelContrast.enhance(pixels,w,h,mode),0,w,margin,margin,w,h)
    return Bitmap.createScaledBitmap(boosted,(boosted.width*1.6).toInt(),(boosted.height*1.6).toInt(),true).also {
        if(it!==boosted)boosted.recycle()
    }
}

private const val VARIANTS=4

private fun insideGuide(view:PreviewView, preview:Rect, guide:Rect):Bitmap? {
    if(preview.isEmpty || guide.isEmpty || view.previewStreamState.value!=PreviewView.StreamState.STREAMING)return null
    val frame=view.bitmap ?: return null
    try {
        val sx=frame.width/preview.width;val sy=frame.height/preview.height
        val x=kotlin.math.ceil((guide.left-preview.left)*sx).toInt().coerceIn(0,frame.width)
        val y=kotlin.math.ceil((guide.top-preview.top)*sy).toInt().coerceIn(0,frame.height)
        val endX=kotlin.math.floor((guide.right-preview.left)*sx).toInt().coerceIn(0,frame.width)
        val endY=kotlin.math.floor((guide.bottom-preview.top)*sy).toInt().coerceIn(0,frame.height)
        if(endX<=x || endY<=y)return null
        // The guide has an inset on every side so the crop is a separate bitmap.
        val crop=Bitmap.createBitmap(frame,x,y,endX-x,endY-y)
        return if(crop===frame)crop.copy(Bitmap.Config.ARGB_8888,false) else crop
    }finally{frame.recycle()}
}

@Composable fun CameraScan(mode:String,onResult:(String)->Unit,onCancel:()->Unit){
    val ctx=LocalContext.current;val owner=LocalLifecycleOwner.current
    val view=remember{PreviewView(ctx).apply{layoutParams=ViewGroup.LayoutParams(-1,-1);scaleType=PreviewView.ScaleType.FIT_CENTER;implementationMode=PreviewView.ImplementationMode.COMPATIBLE}}
    val provider=remember{ProcessCameraProvider.getInstance(ctx)};val callback by rememberUpdatedState(onResult)
    var camera by remember{mutableStateOf<Camera?>(null)};var torch by remember{mutableStateOf(false)};var error by remember{mutableStateOf("")}
    val singleRead=remember(mode){AtomicBoolean(false)}
    var previewBounds by remember { mutableStateOf(Rect.Zero) }
    var guideBounds by remember { mutableStateOf(Rect.Zero) }
    DisposableEffect(mode){
        val closed=AtomicBoolean(false);val done=AtomicBoolean(false)
        val executor=ContextCompat.getMainExecutor(ctx)
        val barcode=BarcodeScanning.getClient();val ocr=TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        val recentDates=ArrayDeque<Set<String>>()
        var manualPasses=0
        var pass=0
        val worker=java.util.concurrent.Executors.newSingleThreadExecutor()
        lateinit var scan:Runnable
        fun next(){if(!closed.get()&&!done.get())view.postDelayed(scan,160)}
        fun recognize(bitmap:Bitmap,manual:Boolean){
            if(closed.get()){bitmap.recycle();return}
            val image=InputImage.fromBitmap(bitmap,0)
            if(mode=="date")ocr.process(image).addOnSuccessListener{result->
                // The whole text too: a keyword can sit on the line above the date ("entro fine" / "08/27").
                val candidates=Dates.labels(result.text).toMutableSet()
                val lines=result.textBlocks.flatMap { it.lines }
                // ML Kit sometimes puts the three date fields in different text blocks.
                val bands=mutableListOf<MutableList<com.google.mlkit.vision.text.Text.Line>>()
                for(line in lines.sortedBy { it.boundingBox?.centerY() }) {
                    candidates.addAll(Dates.labels(line.text))
                    val box=line.boundingBox ?: continue
                    val band=bands.lastOrNull()
                    val anchor=band?.firstOrNull()?.boundingBox
                    if(anchor!=null && kotlin.math.abs(anchor.centerY()-box.centerY()) <= minOf(anchor.height(),box.height())*0.5)
                        band.add(line)
                    else bands.add(mutableListOf(line))
                }
                for(band in bands) {
                    val group=mutableListOf<String>()
                    var right:Int?=null
                    for(line in band.sortedBy { it.boundingBox!!.left }) {
                        val box=line.boundingBox!!
                        if(right!=null && box.left-right > box.height()*2) {
                            candidates.addAll(Dates.labels(group.joinToString(" ")))
                            group.clear()
                        }
                        group.add(line.text);right=box.right
                    }
                    candidates.addAll(Dates.labels(group.joinToString(" ")))
                }
                // Two readings within two full cycles of variants: a date that only one
                // variant can read (dot-matrix print, light ink) still becomes stable.
                recentDates.addLast(candidates)
                if(recentDates.size>2*VARIANTS)recentDates.removeFirst()
                val stable=candidates.filter { date -> manual || recentDates.count { date in it } >= 2 }.sorted()
                if(stable.isNotEmpty()&&!closed.get()&&done.compareAndSet(false,true))
                    callback(stable.joinToString("|"))
                else if(manual && manualPasses==0 && !closed.get())error=ctx.getString(R.string.date_unreadable)
            }.addOnCompleteListener{bitmap.recycle();next()}
            else barcode.process(image).addOnSuccessListener{results->val value=results.mapNotNull{it.rawValue}.firstOrNull{if(mode=="pair")it.startsWith("{") else Dates.code(it)!=null};if(value!=null&&!closed.get()&&done.compareAndSet(false,true))callback(value)}.addOnCompleteListener{bitmap.recycle();next()}
        }
        scan=Runnable{
            if(!closed.get()&&!done.get()){
                val crop=insideGuide(view,previewBounds,guideBounds)
                if(crop==null)next()
                else{
                    if(singleRead.getAndSet(false))manualPasses=VARIANTS
                    val manual=manualPasses>0
                    // 0: camera frame; 1-3: LabelContrast PLAIN, DOTTED, DOTTED_CLOSED.
                    val variant=if(manual)VARIANTS-manualPasses-- else pass++%VARIANTS
                    if(mode!="date" || variant==0)recognize(crop,manual)
                    else worker.execute {
                        val enhanced=runCatching{labelBitmap(crop,variant-1)}.getOrElse{crop}
                        if(enhanced!==crop)crop.recycle()
                        executor.execute{recognize(enhanced,manual)}
                    }
                }
            }
        }
        view.post(scan)
        provider.addListener({if(!closed.get())try{val p=provider.get();val preview=Preview.Builder().build().also{it.setSurfaceProvider(view.surfaceProvider)};p.unbindAll();camera=p.bindToLifecycle(owner,CameraSelector.DEFAULT_BACK_CAMERA,preview)}catch(e:Exception){error=e.message?:ctx.getString(R.string.camera_unavailable)}},executor)
        view.setOnTouchListener { _,event->
            if(event.action==android.view.MotionEvent.ACTION_UP){
                val point=view.meteringPointFactory.createPoint(event.x,event.y)
                camera?.cameraControl?.startFocusAndMetering(FocusMeteringAction.Builder(point).build())
                view.performClick()
            }
            true
        }
        onDispose{view.setOnTouchListener(null);closed.set(true);view.removeCallbacks(scan);worker.shutdown();if(provider.isDone)runCatching{provider.get().unbindAll()};barcode.close();ocr.close()}
    }
    Column(Modifier.fillMaxSize().safeDrawingPadding().padding(20.dp),verticalArrangement=Arrangement.spacedBy(14.dp)){
        Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically){Text("EXPIRYLENS",color=MaterialTheme.colorScheme.primary,fontWeight=FontWeight.Bold,modifier=Modifier.weight(1f));TextButton(onClick=onCancel){Text(stringResource(R.string.close))}}
        Text(stringResource(when(mode){"date"->R.string.read_expiry;"pair"->R.string.connect_server;else->R.string.scan_product}),style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.SemiBold)
        Text(stringResource(when(mode){"date"->R.string.hint_date;"pair"->R.string.hint_pair;else->R.string.hint_barcode}),color=MaterialTheme.colorScheme.onSurfaceVariant)
        if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
        Box(Modifier.weight(1f).fillMaxWidth().background(Color.Black,RoundedCornerShape(20.dp)),contentAlignment=Alignment.Center){
            AndroidView(factory={view},modifier=Modifier.fillMaxSize().onGloballyPositioned{previewBounds=it.boundsInRoot()}.clip(RoundedCornerShape(20.dp)))
            Box(Modifier.fillMaxWidth(if(mode=="pair") .72f else .88f).aspectRatio(if(mode=="pair") 1f else if(mode=="date")4.5f else 2.5f).border(2.dp,MaterialTheme.colorScheme.primary).padding(2.dp)){
                Box(Modifier.fillMaxSize().onGloballyPositioned{guideBounds=it.boundsInRoot()})
            }
        }
        Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(10.dp)){
            if(mode=="date")Button(onClick={error="";singleRead.set(true)},modifier=Modifier.weight(1f)){Text(stringResource(R.string.read_now))}
            Button(onClick={torch=!torch;camera?.cameraControl?.enableTorch(torch)},enabled=camera?.cameraInfo?.hasFlashUnit()==true,modifier=Modifier.weight(1f).heightIn(min=50.dp)){Text(stringResource(if(torch)R.string.torch_off else R.string.torch))}
            OutlinedButton(onClick=onCancel,modifier=Modifier.weight(1f).heightIn(min=50.dp)){Text(stringResource(if(mode=="pair")R.string.back else R.string.manual))}
        }
    }
}
