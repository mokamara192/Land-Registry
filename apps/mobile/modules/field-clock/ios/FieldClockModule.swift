import Darwin
import ExpoModulesCore
import Foundation

public final class FieldClockModule: Module {
  public func definition() -> ModuleDefinition {
    Name("FieldClock")

    Function("observe") { () throws -> [String: Any] in
      var boot = timeval()
      var size = MemoryLayout<timeval>.size
      guard sysctlbyname("kern.boottime", &boot, &size, nil, 0) == 0,
        size == MemoryLayout<timeval>.size, boot.tv_sec > 0 else {
        throw NSError(domain: "FieldClock", code: 1,
          userInfo: [NSLocalizedDescriptionKey: "Boot observation unavailable"])
      }
      var timebase = mach_timebase_info_data_t()
      guard mach_timebase_info(&timebase) == KERN_SUCCESS, timebase.denom > 0 else {
        throw NSError(domain: "FieldClock", code: 2,
          userInfo: [NSLocalizedDescriptionKey: "Monotonic clock unavailable"])
      }
      // Continuous time includes sleep; wall time alone cannot extend a grant.
      let elapsedMs = Double(mach_continuous_time()) * Double(timebase.numer)
        / Double(timebase.denom) / 1_000_000
      return [
        "wallMs": Date().timeIntervalSince1970 * 1000,
        "elapsedMs": elapsedMs,
        "boot": "\(boot.tv_sec):\(boot.tv_usec)"
      ]
    }

    AsyncFunction("protectStorage") { (uri: String) throws in
      let manager = FileManager.default
      guard let requested = URL(string: uri), requested.isFileURL,
        let documents = manager.urls(for: .documentDirectory, in: .userDomainMask).first else {
        throw NSError(domain: "FieldClock", code: 3,
          userInfo: [NSLocalizedDescriptionKey: "Private storage path required"])
      }
      let root = documents.appendingPathComponent("field", isDirectory: true)
        .resolvingSymlinksInPath().standardizedFileURL
      var directory = requested.resolvingSymlinksInPath().standardizedFileURL
      guard directory.path.hasPrefix(root.path + "/") else {
        throw NSError(domain: "FieldClock", code: 4,
          userInfo: [NSLocalizedDescriptionKey: "Storage is outside the field vault"])
      }
      var values = URLResourceValues()
      values.isExcludedFromBackup = true
      try directory.setResourceValues(values)
      try manager.setAttributes([.protectionKey: FileProtectionType.complete],
        ofItemAtPath: directory.path)
    }
  }
}
