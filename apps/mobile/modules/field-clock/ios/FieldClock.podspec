Pod::Spec.new do |s|
  s.name = 'FieldClock'
  s.version = '0.9.0'
  s.summary = 'Local elapsed-time and protected-storage integration for SL-DLRBVP.'
  s.description = 'A private Expo module behind the shared React Native field application.'
  s.license = { :type => 'UNLICENSED' }
  s.author = 'SL-DLRBVP project'
  s.homepage = 'https://docs.expo.dev/modules/'
  s.source = { :git => 'https://dlrbvp.invalid/local-field-clock' }
  s.platforms = { :ios => '16.4' }
  s.swift_version = '5.9'
  s.static_framework = true
  s.dependency 'ExpoModulesCore'
  s.source_files = '**/*.swift'
  s.resource_bundles = { 'FieldClockPrivacy' => ['PrivacyInfo.xcprivacy'] }
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
