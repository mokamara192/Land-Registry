package org.sl.dlrbvp.clock

import android.os.SystemClock
import android.provider.Settings
import android.view.WindowManager
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class FieldClockModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("FieldClock")
    Function("observe") {
      val context = appContext.reactContext ?: throw IllegalStateException("Device context unavailable")
      val boot = Settings.Global.getInt(context.contentResolver, Settings.Global.BOOT_COUNT, -1)
      if (boot < 0) throw IllegalStateException("Boot observation unavailable")
      mapOf("wallMs" to System.currentTimeMillis().toDouble(),
        "elapsedMs" to SystemClock.elapsedRealtime().toDouble(), "boot" to boot.toString())
    }
    OnActivityEntersForeground {
      appContext.currentActivity?.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
    }
  }
}
