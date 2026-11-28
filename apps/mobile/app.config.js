// Extends app.json with settings that depend on build-time env vars.
//
// Google sign-in on iPhone needs the iOS OAuth client's URL scheme in the
// app. Until EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID is set (eas.json), the plugin
// is left out and the Google button is hidden on iOS.
module.exports = ({ config }) => {
  const iosClientId = process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID;
  if (iosClientId) {
    const id = iosClientId.replace('.apps.googleusercontent.com', '');
    config.plugins = [
      ...config.plugins,
      ['@react-native-google-signin/google-signin', { iosUrlScheme: `com.googleusercontent.apps.${id}` }],
    ];
  }
  return config;
};
