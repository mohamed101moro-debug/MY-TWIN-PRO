const DEV_ANDROID_ADMOB_APP_ID = 'ca-app-pub-3940256099942544~3347511713';
const DEV_IOS_ADMOB_APP_ID = 'ca-app-pub-3940256099942544~1458002511';

module.exports = ({ config }) => {
  const profile = process.env.EAS_BUILD_PROFILE || 'development';
  const platform = process.env.EAS_BUILD_PLATFORM || 'android';
  const isProduction = profile === 'production';
  const androidAppId = process.env.ADMOB_ANDROID_APP_ID || '';
  const iosAppId = process.env.ADMOB_IOS_APP_ID || '';

  // Never ship Google's sample application IDs in a production binary.
  const shouldConfigureAds = isProduction
    ? (platform === 'ios' ? Boolean(iosAppId) : Boolean(androidAppId))
    : true;

  const plugins = (config.plugins || []).filter((plugin) => {
    const name = Array.isArray(plugin) ? plugin[0] : plugin;
    return name !== 'react-native-google-mobile-ads';
  });

  if (shouldConfigureAds) {
    plugins.push([
      'react-native-google-mobile-ads',
      {
        androidAppId: androidAppId || DEV_ANDROID_ADMOB_APP_ID,
        iosAppId: iosAppId || DEV_IOS_ADMOB_APP_ID,
      },
    ]);
  }

  return {
    ...config,
    plugins,
    extra: {
      ...(config.extra || {}),
      admobConfigured: shouldConfigureAds,
    },
  };
};
