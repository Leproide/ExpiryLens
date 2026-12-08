// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.
package org.expirylens

import android.Manifest
import android.app.DatePickerDialog
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.OffsetMapping
import androidx.compose.ui.text.input.TransformedText
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.*
import org.json.JSONObject
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale

private val Blue=Color(0xFF234FB1)
private val Background=Color(0xFFF4F6F9)
private val Panel=Color.White
private val PrimaryText=Color(0xFF202939)
private val Muted=Color(0xFF536174)
private val Amber=Color(0xFF874900)
private val Coral=Color(0xFFAD283B)
private val Shape=RoundedCornerShape(14.dp)
// Dates follow the phone language (English or Italian resources).
private val DateFormat get()=DateTimeFormatter.ofPattern("dd MMM yyyy",Locale.getDefault())
private val Scheme=lightColorScheme(
    primary=Blue,onPrimary=Color.White,primaryContainer=Color(0xFFE1EAFF),onPrimaryContainer=Color(0xFF123370),
    tertiary=Amber,secondary=Muted,onSecondary=Color.White,secondaryContainer=Color(0xFFE4EBF9),onSecondaryContainer=Color(0xFF233A68),
    background=Background,onBackground=PrimaryText,surface=Panel,onSurface=PrimaryText,
    surfaceVariant=Color(0xFFE9EDF3),onSurfaceVariant=Muted,outline=Color(0xFF738094),
    surfaceContainer=Panel,surfaceContainerHigh=Color(0xFFF0F3F8),error=Coral)

private val DarkScheme=darkColorScheme(
    primary=Color(0xFFACC7FF),onPrimary=Color(0xFF162E59),background=Color(0xFF10141B),
    onBackground=Color(0xFFE6EAF1),surface=Color(0xFF19202B),onSurface=Color(0xFFE6EAF1),
    secondaryContainer=Color(0xFF293951),onSecondaryContainer=Color(0xFFDCE8FF),
    surfaceVariant=Color(0xFF26303E),onSurfaceVariant=Color(0xFFB4BECD),
    tertiary=Color(0xFFFFC27E),error=Color(0xFFFFA6AE),outline=Color(0xFF8591A3),
    surfaceContainer=Color(0xFF19202B),surfaceContainerHigh=Color(0xFF26303E))

class MainActivity:ComponentActivity(){
    private var resumes by mutableIntStateOf(0)
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        AppReleaseWorker.schedule(this)
        val prefs=getSharedPreferences("settings",MODE_PRIVATE)
        ReminderWorker.schedule(this);ReminderAlarm.schedule(this);CatalogWorker.schedule(this)
        setContent{
            var dark by remember{mutableStateOf(prefs.getBoolean("darkTheme",true))}
            val colors=if(dark)DarkScheme else Scheme
            SideEffect{
                window.statusBarColor=colors.background.toArgb()
                window.navigationBarColor=colors.background.toArgb()
                androidx.core.view.WindowCompat.getInsetsController(window,window.decorView).apply{
                    isAppearanceLightStatusBars=!dark;isAppearanceLightNavigationBars=!dark
                }
            }
            MaterialTheme(colorScheme=colors){Surface(Modifier.fillMaxSize(),color=colors.background){
                UpdatePrompt(this@MainActivity,resumes)
                ExpiryApp(dark,{value->dark=value;prefs.edit().putBoolean("darkTheme",value).apply()},resumes)
            }}
        }
    }
    override fun onResume(){super.onResume();resumes++;ReminderWorker.now(this);CatalogWorker.now(this)}
}

@Composable private fun MenuArrow(){
    val arrowColor=MaterialTheme.colorScheme.onSurfaceVariant
    androidx.compose.foundation.Canvas(Modifier.size(12.dp,8.dp)){
        val line=androidx.compose.ui.graphics.Path().apply{
            moveTo(1f,1f);lineTo(size.width/2,size.height-1f);lineTo(size.width-1f,1f)
        }
        drawPath(line,arrowColor,style=androidx.compose.ui.graphics.drawscope.Stroke(width=1.5.dp.toPx()))
    }
}
@Composable private fun Label(s:String){Text(s,style=MaterialTheme.typography.labelLarge,color=MaterialTheme.colorScheme.onSurfaceVariant,fontWeight=FontWeight.Medium)}
@Composable private fun Section(title:String,subtitle:String=""){
    Text(title,style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.SemiBold)
    if(subtitle.isNotBlank())Text(subtitle,color=MaterialTheme.colorScheme.onSurfaceVariant,style=MaterialTheme.typography.bodyMedium)
}
@Composable private fun PanelCard(content:@Composable ColumnScope.()->Unit){
    Card(Modifier.fillMaxWidth(),shape=Shape,colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surface)){
        Column(Modifier.padding(18.dp),verticalArrangement=Arrangement.spacedBy(10.dp),content=content)
    }
}
@Composable private fun Field(value:String,change:(String)->Unit,label:String){
    OutlinedTextField(value,change,Modifier.fillMaxWidth(),label={Text(label)},singleLine=true,shape=RoundedCornerShape(14.dp))
}
private fun italianDateMask(monthOnly: Boolean) = VisualTransformation { raw ->
    val digits = raw.text
    val formatted = buildString {
        digits.forEachIndexed { index, digit ->
            if (index == 2 || (!monthOnly && index == 4)) append('/')
            append(digit)
        }
    }
    TransformedText(AnnotatedString(formatted), object : OffsetMapping {
        override fun originalToTransformed(offset: Int) =
            offset + (if (offset >= 2 && digits.length > 2) 1 else 0) +
                (if (!monthOnly && offset >= 4 && digits.length > 4) 1 else 0)
        override fun transformedToOriginal(offset: Int) =
            formatted.take(offset).count { it != '/' }
    })
}

@Composable private fun ExpiryField(value: String, monthOnly: Boolean, change: (String) -> Unit) {
    OutlinedTextField(value, { input ->
        val monthYear = Regex("""\d{1,2}[./-]\d{4}""").matches(input)
        val monthEnd = if (monthYear) Dates.parse(input).singleOrNull() else null
        val digits = input.filter { it in '0'..'9' }
        if (monthEnd != null) change(if (monthOnly) Dates.digits(monthEnd).drop(2) else Dates.digits(monthEnd))
        else if (digits.length <= (if(monthOnly) 6 else 8)) change(digits)
    }, Modifier.fillMaxWidth(), singleLine=true, label={Text(stringResource(if(monthOnly) R.string.expiry_label_month else R.string.expiry_label_day))},
       isError=value.length==(if(monthOnly) 6 else 8) && Dates.manual(value,monthOnly)==null,
       visualTransformation=italianDateMask(monthOnly),
       keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Number))
}

@Composable private fun Action(label:String,enabled:Boolean=true,onClick:()->Unit){
    Button(onClick=onClick,enabled=enabled,modifier=Modifier.fillMaxWidth().heightIn(min=52.dp),shape=RoundedCornerShape(16.dp)){Text(label,fontWeight=FontWeight.SemiBold)}
}
@Composable private fun Secondary(label:String,enabled:Boolean=true,onClick:()->Unit){
    OutlinedButton(onClick=onClick,enabled=enabled,modifier=Modifier.fillMaxWidth().heightIn(min=46.dp),shape=RoundedCornerShape(14.dp)){Text(label)}
}
@Composable private fun Stat(n:Int,label:String,color:Color,modifier:Modifier=Modifier){
    Column(modifier.background(MaterialTheme.colorScheme.surface,Shape).padding(12.dp),verticalArrangement=Arrangement.spacedBy(4.dp)){
        Text(n.toString(),style=MaterialTheme.typography.headlineMedium,color=color,fontWeight=FontWeight.Bold)
        Text(label,style=MaterialTheme.typography.labelMedium,color=MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
private fun left(item:JSONObject)=ChronoUnit.DAYS.between(LocalDate.now(),LocalDate.parse(item.getString("expiry")))

@Composable fun ExpiryApp(dark:Boolean,onDarkChange:(Boolean)->Unit,resumes:Int){
    val ctx=LocalContext.current
    val store=remember{Store(ctx.applicationContext)}
    val scope=rememberCoroutineScope()
    var paired by remember{mutableStateOf(store.paired())}
    var screen by remember{mutableStateOf(if(paired)"home" else "welcome")}
    var records by remember{mutableStateOf(emptyList<JSONObject>())}
    var monthOnly by remember { mutableStateOf(false) }
    var removal by remember { mutableStateOf<JSONObject?>(null) }
    // Group being edited (units with the same EAN, name, expiry, location and kind) and its draft values.
    var editing by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var editExpiry by remember { mutableStateOf("") };var editMonthOnly by remember { mutableStateOf(false) }
    var editLocation by remember { mutableStateOf("") };var editQty by remember { mutableStateOf("1") };var editPlaceMenu by remember { mutableStateOf(false) }
    var status by remember{mutableStateOf("")};var busy by remember{mutableStateOf(false)}
    var ean by remember{mutableStateOf("")};var name by remember{mutableStateOf("")};var expiry by remember{mutableStateOf("")};var kind by remember{mutableStateOf("unknown")}
    var location by remember{mutableStateOf(store.prefs.getString("lastLocation",null) ?: ctx.getString(R.string.place_fridge))}
    var places by remember{mutableStateOf(store.prefs.getStringSet("places", emptySet()).orEmpty().toSet())}
    var placeMenu by remember{mutableStateOf(false)}
    var newPlace by remember{mutableStateOf<String?>(null)}
    var searchVisible by remember{mutableStateOf(false)};var qty by remember{mutableStateOf("1")};var originalName by remember{mutableStateOf("")}
    var pairJson by remember{mutableStateOf("")};var deviceName by remember{mutableStateOf(Build.MODEL)}
    var days by remember{mutableStateOf(store.prefs.getInt("days",3).toString())};var continuous by remember{mutableStateOf(true)}
    var catalogMode by remember{mutableStateOf(store.catalogMode())}
    var installed by remember{mutableStateOf(store.prefs.getString("catalogInstalledScope","").orEmpty())}
    var candidates by remember{mutableStateOf(emptyList<String>())};var pendingScan by remember{mutableStateOf("barcode")}
    var lookupState by remember{mutableStateOf("missing")};var query by remember{mutableStateOf("")};var filter by remember{mutableStateOf("all")}
    fun refresh(){scope.launch{records=withContext(Dispatchers.IO){store.items()};installed=store.prefs.getString("catalogInstalledScope","").orEmpty()}}
    fun task(block:()->Unit,after:()->Unit={}){if(busy)return;scope.launch{busy=true;status="";try{withContext(Dispatchers.IO){block()};after();refresh()}catch(e:CancellationException){throw e}catch(e:Exception){status=e.message?:ctx.getString(R.string.operation_failed)}finally{busy=false}}}
    fun choosePlace(value:String){
        places=places+value
        if(screen=="modify"){editLocation=value;store.prefs.edit().putStringSet("places",places).apply()}
        else{location=value;store.prefs.edit().putString("lastLocation",value).putStringSet("places",places).apply()}
        placeMenu=false;editPlaceMenu=false
    }
    fun startEdit(group:List<JSONObject>){
        val first=group.first()
        editing=group;editMonthOnly=false;editExpiry=Dates.digits(LocalDate.parse(first.getString("expiry")))
        editLocation=first.optString("location");editQty=group.size.toString();status="";screen="modify"
    }
    newPlace?.let{draft->
        AlertDialog(onDismissRequest={newPlace=null},title={Text(stringResource(R.string.new_place))},
            text={Field(draft,{if(it.length<=100)newPlace=it},stringResource(R.string.place_name))},
            confirmButton={TextButton(enabled=draft.isNotBlank(),onClick={choosePlace(draft.trim());newPlace=null}){Text(stringResource(R.string.add))}},
            dismissButton={TextButton(onClick={newPlace=null}){Text(stringResource(R.string.cancel))}})
    }
    removal?.let { item ->
        AlertDialog(onDismissRequest={removal=null}, title={Text(stringResource(R.string.remove_title))},
            text={Text(item.getString("name") + " · " + LocalDate.parse(item.getString("expiry")).format(DateFormat))},
            confirmButton={TextButton(onClick={
                removal=null
                task({store.remove(item.getString("id"));ReminderWorker.now(ctx)})
            }){Text(stringResource(R.string.remove))}},
            dismissButton={TextButton(onClick={removal=null}){Text(stringResource(R.string.cancel))}})
    }
    val cameraPermission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){ok->if(ok)screen=pendingScan else {status=ctx.getString(R.string.camera_denied);screen=if(pendingScan=="pair")"welcome" else "edit"}}
    fun enabled()=store.prefs.getBoolean("remindersEnabled",true) && ReminderWorker.allowed(ctx)
    var noticeEnabled by remember{mutableStateOf(enabled())}
    val power=remember{ctx.getSystemService(android.os.PowerManager::class.java)}
    fun unrestricted()=power.isIgnoringBatteryOptimizations(ctx.packageName)
    fun backgroundRestricted()=Build.VERSION.SDK_INT>=28 && ctx.getSystemService(android.app.ActivityManager::class.java).isBackgroundRestricted
    var batteryFree by remember{mutableStateOf(unrestricted())}
    var restricted by remember{mutableStateOf(backgroundRestricted())}
    LaunchedEffect(resumes){noticeEnabled=enabled();batteryFree=unrestricted();restricted=backgroundRestricted()}
    fun openAppSettings(){
        runCatching{ctx.startActivity(android.content.Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,android.net.Uri.parse("package:"+ctx.packageName)))}
    }
    // System dialog: the user decides. Fallback to the list of apps, then to the app details.
    fun requestBattery(){
        store.prefs.edit().putBoolean("requestedBattery",true).apply()
        try{ctx.startActivity(android.content.Intent(android.provider.Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,android.net.Uri.parse("package:"+ctx.packageName)))}
        catch(e:android.content.ActivityNotFoundException){
            try{ctx.startActivity(android.content.Intent(android.provider.Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))}
            catch(e:android.content.ActivityNotFoundException){openAppSettings()}
        }
    }
    val appVersion=remember{runCatching{ctx.packageManager.getPackageInfo(ctx.packageName,0).versionName}.getOrNull().orEmpty()}
    // Asked once per app version, right after notifications are allowed: without it reminders
    // and the hourly notice can arrive late. Later only from the button in Settings.
    fun afterNotificationsOn(){
        if(unrestricted() || store.prefs.getString("batteryAsked","")==appVersion)return
        store.prefs.edit().putString("batteryAsked",appVersion).apply()
        requestBattery()
    }
    fun openNotificationSettings(){
        val manager=ctx.getSystemService(android.app.NotificationManager::class.java)
        val blocked=manager.getNotificationChannel(ReminderWorker.channel(ctx))?.importance==android.app.NotificationManager.IMPORTANCE_NONE
        val intent=android.content.Intent(if(blocked && manager.areNotificationsEnabled())
            android.provider.Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS else android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
            .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE,ctx.packageName)
            .putExtra(android.provider.Settings.EXTRA_CHANNEL_ID,ReminderWorker.channel(ctx))
        ctx.startActivity(intent)
    }
    fun openChannelSettings(){
        ReminderWorker.ensureChannel(ctx)
        runCatching{ctx.startActivity(android.content.Intent(android.provider.Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
            .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE,ctx.packageName)
            .putExtra(android.provider.Settings.EXTRA_CHANNEL_ID,ReminderWorker.channel(ctx)))}
    }
    var repeatHourly by remember{mutableStateOf(store.prefs.getBoolean("repeatHourly",true))}
    var soundTick by remember{mutableIntStateOf(0)}
    var soundName by remember{mutableStateOf("")}
    LaunchedEffect(resumes,soundTick){
        soundName=withContext(Dispatchers.IO){
            val channel=ctx.getSystemService(android.app.NotificationManager::class.java).getNotificationChannel(ReminderWorker.channel(ctx))
            val sound=channel?.sound
            when{
                channel==null || sound==android.provider.Settings.System.DEFAULT_NOTIFICATION_URI->ctx.getString(R.string.sound_default)
                sound==null->ctx.getString(R.string.sound_silent)
                else->runCatching{android.media.RingtoneManager.getRingtone(ctx,sound)?.getTitle(ctx)}.getOrNull()?:ctx.getString(R.string.sound_custom)
            }
        }
    }
    // System sound picker; the returned sound is checked in ReminderWorker.setSound.
    val soundPicker=rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()){result->
        val data=result.data
        if(result.resultCode==android.app.Activity.RESULT_OK && data!=null){
            @Suppress("DEPRECATION") val uri=data.getParcelableExtra<android.net.Uri>(android.media.RingtoneManager.EXTRA_RINGTONE_PICKED_URI)
            status=ctx.getString(if(ReminderWorker.setSound(ctx,uri))R.string.sound_saved else R.string.sound_invalid)
            soundTick++;ReminderWorker.now(ctx)
        }
    }
    fun chooseSound(){
        ReminderWorker.ensureChannel(ctx)
        val current=ctx.getSystemService(android.app.NotificationManager::class.java).getNotificationChannel(ReminderWorker.channel(ctx))?.sound
        val intent=android.content.Intent(android.media.RingtoneManager.ACTION_RINGTONE_PICKER)
            .putExtra(android.media.RingtoneManager.EXTRA_RINGTONE_TYPE,android.media.RingtoneManager.TYPE_NOTIFICATION)
            .putExtra(android.media.RingtoneManager.EXTRA_RINGTONE_SHOW_DEFAULT,true)
            .putExtra(android.media.RingtoneManager.EXTRA_RINGTONE_SHOW_SILENT,true)
            .putExtra(android.media.RingtoneManager.EXTRA_RINGTONE_DEFAULT_URI,android.provider.Settings.System.DEFAULT_NOTIFICATION_URI)
            .putExtra(android.media.RingtoneManager.EXTRA_RINGTONE_EXISTING_URI,current)
            .putExtra(android.media.RingtoneManager.EXTRA_RINGTONE_TITLE,ctx.getString(R.string.notification_sound))
        try{soundPicker.launch(intent)}catch(e:android.content.ActivityNotFoundException){openChannelSettings()}
    }
    val notifications=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){ok->
        noticeEnabled=enabled()
        if(ok && noticeEnabled){ReminderWorker.now(ctx);status=ctx.getString(R.string.notifications_on);afterNotificationsOn()}
        else status=ctx.getString(R.string.notifications_blocked)
    }
    fun enableNotifications(){
        store.prefs.edit().putBoolean("remindersEnabled",true).remove("lastNotice").apply()
        ReminderWorker.ensureChannel(ctx)
        when{
            ReminderWorker.allowed(ctx)->{noticeEnabled=true;ReminderWorker.now(ctx);status=ctx.getString(R.string.notifications_on);afterNotificationsOn()}
            Build.VERSION.SDK_INT>=33 && ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED &&
                (!store.prefs.getBoolean("requestedNotifications",false) ||
                 (ctx as? android.app.Activity)?.shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS)==true)->{
                store.prefs.edit().putBoolean("requestedNotifications",true).apply()
                notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
            else->openNotificationSettings()
        }
    }
    fun scan(mode:String){status="";pendingScan=mode;if(ctx.checkSelfPermission(Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED)screen=mode else cameraPermission.launch(Manifest.permission.CAMERA)}
    fun useLabel(label:String){
        monthOnly=label.length==7
        expiry=if(monthOnly)label.substring(5,7)+label.take(4) else Dates.digits(LocalDate.parse(label))
    }
    fun reset(){monthOnly=false;ean="";name="";originalName="";expiry="";kind="unknown";qty="1";candidates=emptyList();status=""}
    fun associate(payload:String){val label=deviceName.trim();task({store.pair(payload,label);ReminderWorker.now(ctx);CatalogWorker.now(ctx)},{paired=true;pairJson="";screen="home"})}
    fun resolve(){val code=ean;screen="loading";status="";scope.launch{try{val found=withContext(Dispatchers.IO){store.resolveProduct(code)};name=found.name.orEmpty();originalName=name;lookupState=found.state;if(name.isBlank())screen="unknown" else if(expiry.isEmpty())scan("date")else screen="edit"}catch(e:CancellationException){throw e}catch(e:Exception){lookupState="offline";screen="unknown";status=e.message?:ctx.getString(R.string.lookup_failed)}}}
    val importer=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri->if(uri!=null)task({ctx.contentResolver.openInputStream(uri)!!.use{store.importCatalog(it)}},{status=ctx.getString(R.string.catalog_imported)})}
    // At the first start of each app version (and right after pairing): ask for what the
    // reminders need and is still missing, notifications (Android 13+) then exclusion from
    // battery optimization. Camera and "install unknown apps" are asked when used.
    LaunchedEffect(paired){
        if(!paired || !store.prefs.getBoolean("remindersEnabled",true) || store.prefs.getString("permissionsChecked","")==appVersion)return@LaunchedEffect
        store.prefs.edit().putString("permissionsChecked",appVersion).apply()
        ReminderWorker.ensureChannel(ctx)
        when{
            ReminderWorker.allowed(ctx)->afterNotificationsOn()
            Build.VERSION.SDK_INT>=33 && ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED->{
                store.prefs.edit().putBoolean("requestedNotifications",true).apply()
                notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
            // Turned off in the system settings: the Notifications panel shows it, no page opened by itself.
        }
    }
    LaunchedEffect(Unit){while(true){if(!busy){records=withContext(Dispatchers.IO){store.items()};installed=store.prefs.getString("catalogInstalledScope","").orEmpty()};delay(3000)}}
    BackHandler(screen!="home"&&screen!="welcome"){
        if(!busy&&screen!="loading")screen=when(screen){"date"->"edit";"pair"->"welcome";else->if(paired)"home" else "welcome"}
    }
    if(screen in listOf("barcode","date","pair")){
        CameraScan(screen,{raw->when(screen){
            "pair"->{pairJson=raw;screen="welcome";associate(raw)}
            "date"->{monthOnly=false;candidates=raw.split('|');expiry="";candidates.singleOrNull()?.let(::useLabel);screen="edit"}
            else->{val code=Dates.code(raw);if(code!=null){ean=code.ean;monthOnly=false;expiry=code.date?.let(Dates::digits)?:"";kind=code.kind;resolve()}}
        }},{screen=when(screen){"pair"->"welcome";else->"edit"}});return
    }
    Column(Modifier.fillMaxSize().safeDrawingPadding().padding(horizontal=20.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
        Row(Modifier.fillMaxWidth().padding(top=14.dp,bottom=2.dp),verticalAlignment=Alignment.CenterVertically){
            Column(Modifier.weight(1f)){
                Text(if(screen=="home") stringResource(R.string.title_pantry) else "ExpiryLens",style=MaterialTheme.typography.headlineSmall,
                    color=MaterialTheme.colorScheme.onSurface,fontWeight=FontWeight.SemiBold)
            }
            if(paired&&screen=="home")TextButton(onClick={screen="settings"}){Text(stringResource(R.string.settings))}
            else if(paired&&screen!="loading")TextButton(enabled=!busy,onClick={screen="home"}){Text(stringResource(R.string.close))}
        }
        if(status.isNotBlank())Surface(color=MaterialTheme.colorScheme.surfaceVariant,shape=RoundedCornerShape(12.dp)){Text(status,Modifier.fillMaxWidth().padding(12.dp),color=MaterialTheme.colorScheme.primary,style=MaterialTheme.typography.bodySmall)}
        if(busy)LinearProgressIndicator(Modifier.fillMaxWidth())
        when(screen){
            "welcome"->{Column(Modifier.weight(1f).verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(16.dp)){
                Box(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface,Shape).padding(24.dp)) {Column(verticalArrangement=Arrangement.spacedBy(10.dp)){Label(stringResource(R.string.welcome_step));Text(stringResource(R.string.welcome_title),style=MaterialTheme.typography.displaySmall,fontWeight=FontWeight.Bold);Text(stringResource(R.string.welcome_text),color=MaterialTheme.colorScheme.onSurfaceVariant)}}
                PanelCard{Section(stringResource(R.string.pair_title),stringResource(R.string.pair_text));Field(deviceName,{deviceName=it},stringResource(R.string.device_name));Action(stringResource(R.string.scan_server_qr),!busy&&deviceName.isNotBlank()&&deviceName.length<=100){scan("pair")};Label(stringResource(R.string.paste_payload));Field(pairJson,{pairJson=it},stringResource(R.string.pairing_code));Secondary(stringResource(R.string.pair_manually),!busy&&pairJson.isNotBlank()&&deviceName.isNotBlank()&&deviceName.length<=100){associate(pairJson)}}
                Text(stringResource(R.string.welcome_note),color=MaterialTheme.colorScheme.onSurfaceVariant,style=MaterialTheme.typography.bodySmall)
            }}
            "loading"->{Column(Modifier.weight(1f).fillMaxWidth(),verticalArrangement=Arrangement.Center,horizontalAlignment=Alignment.CenterHorizontally){CircularProgressIndicator();Spacer(Modifier.height(20.dp));Section(stringResource(R.string.searching_product));Text(ean,color=MaterialTheme.colorScheme.onSurfaceVariant);Text(stringResource(R.string.searching_where),color=MaterialTheme.colorScheme.onSurfaceVariant)}}
            "home"->{
                val limit=store.prefs.getInt("days",3)
                val expired=records.count{left(it)<0};val due=records.count{left(it) in 0L..limit.toLong()}
                var filterMenu by remember{mutableStateOf(false)}
                val choices=listOf("all" to records.size,"expired" to expired,"due" to due,
                    "ok" to records.size.minus(expired+due))
                val filterLabels=mapOf("all" to stringResource(R.string.filter_all),"expired" to stringResource(R.string.filter_expired),
                    "due" to stringResource(R.string.filter_due),"ok" to stringResource(R.string.filter_ok))
                Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.SpaceBetween){
                    Box{
                        OutlinedButton(onClick={filterMenu=true}){
                            Text(filterLabels.getValue(filter)+" ("+choices.first{it.first==filter}.second+")")
                            Spacer(Modifier.width(8.dp));MenuArrow()
                        }
                        DropdownMenu(expanded=filterMenu,onDismissRequest={filterMenu=false}){
                            choices.forEach{(name,count)->DropdownMenuItem(text={Text(filterLabels.getValue(name)+" ($count)")},
                                onClick={filter=name;filterMenu=false})}
                        }
                    }
                    TextButton(onClick={searchVisible=!searchVisible;if(!searchVisible)query=""}){Text(stringResource(if(searchVisible)R.string.close_search else R.string.search))}
                }
                if(searchVisible)Field(query,{query=it},stringResource(R.string.search_hint))
                val filtered=records.filter{(query.isBlank()||it.getString("name").contains(query,true)||it.getString("ean").contains(query))&&when(filter){"ok"->left(it)>limit;"expired"->left(it)<0;"due"->left(it) in 0L..limit.toLong();else->true}}
                LazyColumn(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(1.dp)){
                    if(filtered.isEmpty())item{PanelCard{Section(stringResource(if(records.isEmpty())R.string.empty_title else R.string.no_results),stringResource(if(records.isEmpty())R.string.empty_text else R.string.no_results_text))}}
                    // Identical units are one row with their count; "remove" takes away one unit.
                    val groups=filtered.groupBy{Store.groupKey(it)}.values.toList()
                    items(groups,key={it.first().getString("id")}){group->val item=group.first();val remaining=left(item);val color=if(remaining<0)MaterialTheme.colorScheme.error else if(remaining<=limit)MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.onSurfaceVariant
                        var expanded by remember{mutableStateOf(false)}
                        ListItem(headlineContent={Text(item.getString("name")+(if(group.size>1)" ×${group.size}" else ""),maxLines=2,overflow=TextOverflow.Ellipsis)},
                            supportingContent={Column{
                                Text(LocalDate.parse(item.getString("expiry")).format(DateFormat)+" · "+item.optString("location"))
                                if(expanded)Text(stringResource(when(item.getString("kind")){"expiry"->R.string.kind_expiry;"best_before"->R.string.kind_best;else->R.string.kind_unknown_long}))
                            }},
                            trailingContent={Box{
                                TextButton(onClick={expanded=!expanded}){Text(if(remaining<0)stringResource(R.string.expired_badge) else if(remaining==0L)stringResource(R.string.today) else stringResource(R.string.days_left,remaining.toInt()),color=color); Spacer(Modifier.width(4.dp));MenuArrow()}
                                DropdownMenu(expanded=expanded,onDismissRequest={expanded=false}){
                                    DropdownMenuItem(text={Text(stringResource(R.string.edit_item))},enabled=!busy,onClick={expanded=false;startEdit(group)})
                                    DropdownMenuItem(text={Text(stringResource(R.string.remove_consumed))},enabled=!busy,onClick={expanded=false;removal=item})
                                }
                            }})
                    }
                }
                Row(Modifier.fillMaxWidth().padding(bottom=6.dp),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                    Button(enabled=!busy,onClick={reset();scan("barcode")},modifier=Modifier.weight(1f)){Text(stringResource(R.string.scan))}
                    OutlinedButton(enabled=!busy,onClick={reset();screen="edit"},modifier=Modifier.weight(1f)){Text(stringResource(R.string.manual))}
                }
            }
            "unknown"->{Column(Modifier.weight(1f).verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(14.dp)){
                Section(stringResource(R.string.identify),ean)
                PanelCard{Text(stringResource(when(lookupState){"preparing"->R.string.lookup_preparing;"offline"->R.string.lookup_offline;"unauthorized"->R.string.lookup_unauthorized;else->R.string.lookup_missing}),color=MaterialTheme.colorScheme.tertiary)
                    Secondary(stringResource(R.string.retry_lookup),!busy){resolve()};Field(name,{name=it},stringResource(R.string.product_name));Action(stringResource(R.string.save_catalog_continue),!busy&&name.isNotBlank()&&name.length<=300){val code=ean;val label=name.trim();task({store.saveProduct(code,label);ReminderWorker.now(ctx)},{originalName=label;if(expiry.isEmpty())scan("date")else screen="edit"})}}
            }}
            "edit"->{Column(Modifier.weight(1f).verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(12.dp)){
                Section(stringResource(R.string.new_product),stringResource(R.string.check_data))
                PanelCard{Label(stringResource(R.string.step_product));Field(name,{name=it},stringResource(R.string.name));Field(ean,{ean=it},stringResource(R.string.ean_optional));Box{
                    OutlinedButton(onClick={placeMenu=true},modifier=Modifier.fillMaxWidth()){Text(stringResource(R.string.location_fmt,location));Spacer(Modifier.width(8.dp));MenuArrow()}
                    DropdownMenu(expanded=placeMenu,onDismissRequest={placeMenu=false}){
                        val options=(listOf(stringResource(R.string.place_fridge),stringResource(R.string.place_freezer),stringResource(R.string.place_pantry))+places.sorted()+records.map{it.optString("location")}).filter{it.isNotBlank()}.distinct()
                        options.forEach{place->DropdownMenuItem(text={Text(place)},onClick={choosePlace(place)})}
                        DropdownMenuItem(text={Text(stringResource(R.string.add_location))},onClick={placeMenu=false;newPlace=""})
                    }
                };Field(qty,{qty=it},stringResource(R.string.quantity))}
                PanelCard{Label(stringResource(R.string.step_expiry));Row(verticalAlignment=Alignment.CenterVertically){
                    Checkbox(checked=monthOnly,onCheckedChange={enabled->
                        val previous=Dates.manual(expiry,monthOnly)
                        monthOnly=enabled
                        expiry=previous?.let{if(enabled) Dates.digits(it).drop(2) else Dates.digits(it)}.orEmpty()
                    })
                    Text(stringResource(R.string.month_only))
                };ExpiryField(expiry,monthOnly){expiry=it};Secondary(stringResource(R.string.pick_calendar)){val d=Dates.manual(expiry,monthOnly)?:LocalDate.now();DatePickerDialog(ctx,{_,y,m,day->monthOnly=false;expiry=Dates.digits(LocalDate.of(y,m+1,day))},d.year,d.monthValue-1,d.dayOfMonth).show()};Secondary(stringResource(R.string.scan_date)){scan("date")};if(candidates.size>1){Text(stringResource(R.string.multiple_dates),color=MaterialTheme.colorScheme.tertiary);candidates.forEach{d->TextButton(onClick={useLabel(d)}){Text(if(d.length==7)d.substring(5,7)+"/"+d.take(4) else LocalDate.parse(d).format(DateFormat))}}};listOf("expiry" to stringResource(R.string.kind_expiry),"best_before" to stringResource(R.string.kind_best),"unknown" to stringResource(R.string.kind_unknown)).forEach{(k,v)->Row(verticalAlignment=Alignment.CenterVertically){RadioButton(selected=kind==k,onClick={kind=k});Text(v)}}}
                Row(verticalAlignment=Alignment.CenterVertically){Switch(checked=continuous,onCheckedChange={continuous=it});Spacer(Modifier.width(12.dp));Text(stringResource(R.string.continuous))}
            }
                val amount=qty.toIntOrNull()?:0;val parsedDate=Dates.manual(expiry,monthOnly);val valid=parsedDate!=null
                Action(stringResource(if(continuous)R.string.save_next else R.string.save_product),!busy&&name.isNotBlank()&&name.length<=300&&location.length<=100&&valid&&amount in 1..100&&(ean.isBlank()||Dates.valid(ean))){val code=ean;val label=name.trim();val date=requireNotNull(parsedDate).toString();val place=location;val type=kind;val custom=label!=originalName;task({store.add(code,label,date,place,type,amount,custom);ReminderWorker.now(ctx)},{reset();if(continuous)scan("barcode")else screen="home"})};Spacer(Modifier.height(6.dp))
            }
            "modify"->{Column(Modifier.weight(1f).verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(12.dp)){
                val first=editing.firstOrNull()
                Section(stringResource(R.string.edit_title),first?.getString("name").orEmpty())
                if(!store.canEdit())PanelCard{Text(stringResource(R.string.edit_needs_server),color=MaterialTheme.colorScheme.error)}
                PanelCard{Label(stringResource(R.string.step_product));Box{
                    OutlinedButton(onClick={editPlaceMenu=true},modifier=Modifier.fillMaxWidth()){Text(stringResource(R.string.location_fmt,editLocation));Spacer(Modifier.width(8.dp));MenuArrow()}
                    DropdownMenu(expanded=editPlaceMenu,onDismissRequest={editPlaceMenu=false}){
                        val options=(listOf(stringResource(R.string.place_fridge),stringResource(R.string.place_freezer),stringResource(R.string.place_pantry))+places.sorted()+records.map{it.optString("location")}).filter{it.isNotBlank()}.distinct()
                        options.forEach{place->DropdownMenuItem(text={Text(place)},onClick={choosePlace(place)})}
                        DropdownMenuItem(text={Text(stringResource(R.string.add_location))},onClick={editPlaceMenu=false;newPlace=""})
                    }
                };Field(editQty,{if(it.length<=3)editQty=it},stringResource(R.string.quantity))}
                PanelCard{Label(stringResource(R.string.step_expiry));Row(verticalAlignment=Alignment.CenterVertically){
                    Checkbox(checked=editMonthOnly,onCheckedChange={enabled->
                        val previous=Dates.manual(editExpiry,editMonthOnly)
                        editMonthOnly=enabled
                        editExpiry=previous?.let{if(enabled) Dates.digits(it).drop(2) else Dates.digits(it)}.orEmpty()
                    })
                    Text(stringResource(R.string.month_only))
                };ExpiryField(editExpiry,editMonthOnly){editExpiry=it};Secondary(stringResource(R.string.pick_calendar)){val d=Dates.manual(editExpiry,editMonthOnly)?:LocalDate.now();DatePickerDialog(ctx,{_,y,m,day->editMonthOnly=false;editExpiry=Dates.digits(LocalDate.of(y,m+1,day))},d.year,d.monthValue-1,d.dayOfMonth).show()}}
            }
                val amount=editQty.toIntOrNull()?:0;val parsedEdit=Dates.manual(editExpiry,editMonthOnly)
                Action(stringResource(R.string.save_changes),!busy&&editing.isNotEmpty()&&store.canEdit()&&parsedEdit!=null&&amount in 1..100&&editLocation.length<=100){
                    val seen=editing.first();val ids=editing.map{it.getString("id")};val date=requireNotNull(parsedEdit).toString();val place=editLocation;val n=amount
                    task({store.edit(seen,ids,date,place,n);ReminderWorker.now(ctx)},{editing=emptyList();screen="home"})
                };Spacer(Modifier.height(6.dp))
            }
            "settings"->{Column(Modifier.weight(1f).verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(14.dp)){
                Section(stringResource(R.string.settings),stringResource(R.string.settings_subtitle))
                PanelCard{Label(stringResource(R.string.app_updates));ReleasePanel(ctx)}
                PanelCard{Row(verticalAlignment=Alignment.CenterVertically){
                    Text(stringResource(R.string.dark_theme),Modifier.weight(1f));Switch(checked=dark,onCheckedChange=onDarkChange)
                }}
                PanelCard{Label(stringResource(R.string.paired_server));Text(store.prefs.getString("url","").orEmpty());Secondary(stringResource(R.string.sync_inventory),!busy){task({store.sync()},{status=ctx.getString(R.string.inventory_synced)})}}
                PanelCard{Label(stringResource(R.string.offline_catalog));Text(stringResource(R.string.installed_fmt,stringResource(when(installed){"regional"->R.string.catalog_regional;"world"->R.string.catalog_world;else->R.string.none})),color=MaterialTheme.colorScheme.onSurfaceVariant);listOf("server" to stringResource(R.string.catalog_server),"regional" to stringResource(R.string.catalog_regional), "world" to stringResource(R.string.catalog_world)).forEach{(mode,label)->Row(verticalAlignment=Alignment.CenterVertically){RadioButton(selected=catalogMode==mode,enabled=!busy,onClick={catalogMode=mode;store.prefs.edit().putString("catalogScope",mode).apply();CatalogWorker.schedule(ctx);if(mode!="server")CatalogWorker.now(ctx)});Text(label)}};Text(stringResource(R.string.catalog_hint),color=MaterialTheme.colorScheme.onSurfaceVariant,style=MaterialTheme.typography.bodySmall);Secondary(stringResource(R.string.refresh_catalog),!busy&&catalogMode!="server"){task({store.refreshCatalog()},{status=ctx.getString(R.string.catalog_checked)})};Secondary(stringResource(R.string.import_tsv),!busy){importer.launch(arrayOf("*/*"))}}
                PanelCard{Label(stringResource(R.string.notifications));Field(days,{days=it},stringResource(R.string.notice_days));Action(stringResource(R.string.save_notice),(days.toIntOrNull() ?: -1) in 0..30){store.prefs.edit().putInt("days",days.toInt()).apply();ReminderWorker.now(ctx);status=ctx.getString(R.string.prefs_saved)};Secondary(stringResource(if(noticeEnabled)R.string.disable_notifications else R.string.enable_notifications)){
                    if(noticeEnabled){
                        ReminderWorker.disable(ctx,store)
                        noticeEnabled=false;status=ctx.getString(R.string.notifications_off)
                    }else enableNotifications()
                }
                    if(noticeEnabled){
                        Row(verticalAlignment=Alignment.CenterVertically){
                            Switch(checked=repeatHourly,onCheckedChange={repeatHourly=it;store.prefs.edit().putBoolean("repeatHourly",it).apply();ReminderAlarm.schedule(ctx)})
                            Spacer(Modifier.width(12.dp));Text(stringResource(R.string.repeat_hourly))
                        }
                        Text(stringResource(R.string.repeat_hourly_hint),color=MaterialTheme.colorScheme.onSurfaceVariant,style=MaterialTheme.typography.bodySmall)
                        Text(stringResource(R.string.sound_fmt,soundName))
                        Secondary(stringResource(R.string.choose_sound)){chooseSound()}
                        Secondary(stringResource(R.string.channel_settings)){openChannelSettings()}
                    }
                    Text(stringResource(if(batteryFree)R.string.battery_ok else R.string.battery_optimized),color=if(batteryFree)MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error)
                    if(!batteryFree)Secondary(stringResource(R.string.battery_allow)){requestBattery()}
                    if(restricted){Text(stringResource(R.string.background_restricted),color=MaterialTheme.colorScheme.error);Secondary(stringResource(R.string.open_app_settings)){openAppSettings()}}
                    Text(stringResource(R.string.battery_vendor_hint),color=MaterialTheme.colorScheme.onSurfaceVariant,style=MaterialTheme.typography.bodySmall)
                }
                Text(stringResource(R.string.catalogs_credit),color=MaterialTheme.colorScheme.onSurfaceVariant,style=MaterialTheme.typography.bodySmall)
            }}
        }
    }
}
