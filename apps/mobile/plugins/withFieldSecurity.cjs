const { withAndroidManifest, withDangerousMod } = require("expo/config-plugins");
const fs = require("node:fs/promises");
const path = require("node:path");

module.exports = function withFieldSecurity(config) {
  config = withAndroidManifest(config, current => {
    const application = current.modResults.manifest.application[0].$;
    application["android:allowBackup"] = "false";
    application["android:usesCleartextTraffic"] = "false";
    application["android:networkSecurityConfig"] = "@xml/field_network_security";
    return current;
  });
  return withDangerousMod(config, ["android", async current => {
    const resources = path.join(current.modRequest.platformProjectRoot, "app/src/main/res/xml");
    await fs.mkdir(resources, { recursive: true });
    // Development server access remains loopback only (adb reverse). No user CA trust.
    await fs.writeFile(path.join(resources, "field_network_security.xml"), `<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
  <base-config cleartextTrafficPermitted="false"><trust-anchors><certificates src="system"/></trust-anchors></base-config>
  <domain-config cleartextTrafficPermitted="true"><domain>localhost</domain><domain>127.0.0.1</domain></domain-config>
</network-security-config>
`);
    return current;
  }]);
};
