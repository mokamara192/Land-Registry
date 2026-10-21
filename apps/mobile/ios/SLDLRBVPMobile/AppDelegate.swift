import UIKit
import React
import React_RCTAppDelegate
import ReactAppDependencyProvider
import RNAppAuth

@main
class AppDelegate: UIResponder, UIApplicationDelegate, RNAppAuthAuthorizationFlowManager {
  var window: UIWindow?

  // Set by RNAppAuth while an authorization flow is in progress. Weak, so a
  // cancelled flow does not retain the delegate.
  weak var authorizationFlowManagerDelegate: RNAppAuthAuthorizationFlowManagerDelegate?

  var reactNativeDelegate: ReactNativeDelegate?
  var reactNativeFactory: RCTReactNativeFactory?

  func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
  ) -> Bool {
    let delegate = ReactNativeDelegate()
    let factory = RCTReactNativeFactory(delegate: delegate)
    delegate.dependencyProvider = RCTAppDependencyProvider()

    reactNativeDelegate = delegate
    reactNativeFactory = factory

    window = UIWindow(frame: UIScreen.main.bounds)

    factory.startReactNative(
      withModuleName: "SLDLRBVPMobile",
      in: window,
      launchOptions: launchOptions
    )

    return true
  }

  // MARK: - OIDC redirect handling (PR1-M2, ADR-0005)
  //
  // react-native-app-auth performs the Authorization Code + PKCE flow in the
  // system browser. When Keycloak redirects back to sldlrbvp://oauth2redirect,
  // iOS delivers the URL here and it must be forwarded to RNAppAuth, or the
  // sign-in silently never completes.
  //
  // The matching scheme registration is in Info.plist (CFBundleURLTypes).
  //
  // IOS DEVICE VALIDATION PENDING: written alongside the Android
  // implementation as ADR-0011 requires, but not yet exercised on an iOS
  // device or simulator.
  func application(
    _ app: UIApplication,
    open url: URL,
    options: [UIApplication.OpenURLOptionsKey: Any] = [:]
  ) -> Bool {
    return authorizationFlowManagerDelegate?.resumeExternalUserAgentFlow(with: url) ?? false
  }
}

class ReactNativeDelegate: RCTDefaultReactNativeFactoryDelegate {
  override func sourceURL(for bridge: RCTBridge) -> URL? {
    self.bundleURL()
  }

  override func bundleURL() -> URL? {
#if DEBUG
    RCTBundleURLProvider.sharedSettings().jsBundleURL(forBundleRoot: "index")
#else
    Bundle.main.url(forResource: "main", withExtension: "jsbundle")
#endif
  }
}
