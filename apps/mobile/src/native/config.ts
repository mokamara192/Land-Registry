export const config = {
  api: process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000/api/v1",
  issuer: process.env.EXPO_PUBLIC_OIDC_ISSUER ?? "http://localhost:8080/realms/sl-dlrbvp-dev",
  clientId: "sl-dlrbvp-mobile",
  redirectUri: "sl-dlrbvp://oauth/callback",
};
for (const address of [config.api, config.issuer]) {
  const url = new URL(address);
  if (url.username || url.password || url.search || url.hash ||
    (url.protocol !== "https:" && !(__DEV__ && url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname)))) {
    throw new Error("Configure trusted HTTPS endpoints; development permits loopback only.");
  }
}
