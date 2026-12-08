/// Extensible multilingual resources for English (en), Kannada (kn), and Hindi (hi).
class AppL10n {
  final String languageCode;
  const AppL10n(this.languageCode);

  static const List<Map<String, String>> supportedLanguages = [
    {'code': 'en', 'label': 'English'},
    {'code': 'kn', 'label': 'ಕನ್ನಡ (Kannada)'},
    {'code': 'hi', 'label': 'हिन्दी (Hindi)'},
  ];

  static const Map<String, Map<String, String>> _strings = {
    'en': {
      'appName': 'SmartFood AI',
      'tagline': 'Know What You Eat. Choose What You Buy.',
      'login': 'Sign In',
      'register': 'Create Account',
      'email': 'Email Address',
      'password': 'Password',
      'confirmPassword': 'Confirm Password',
      'fullName': 'Full Name',
      'phone': 'Phone Number',
      'forgotPassword': 'Forgot Password?',
      'rememberMe': 'Keep me signed in',
      'logout': 'Log Out',
      'navHome': 'Home',
      'navHistory': 'History',
      'navScan': 'Scan',
      'navSaved': 'Saved',
      'navProfile': 'Profile',
      'skip': 'Skip',
      'next': 'Next',
      'getStarted': 'Get Started',
      'welcome': 'Welcome back',
      'language': 'Language',
      'darkMode': 'Dark Mode',
    },
    'kn': {
      'appName': 'ಸ್ಮಾರ್ಟ್‌ಫುಡ್ AI',
      'tagline': 'ನೀವು ತಿನ್ನುವುದನ್ನು ತಿಳಿಯಿರಿ. ಖರೀದಿಸುವುದನ್ನು ಆಯ್ಕೆಮಾಡಿ.',
      'login': 'ಲಾಗಿನ್ ಆಗಿ',
      'register': 'ಖಾತೆ ತೆರೆಯಿರಿ',
      'email': 'ಇಮೇಲ್ ವಿಳಾಸ',
      'password': 'ಪಾಸ್‌ವರ್ಡ್',
      'confirmPassword': 'ಪಾಸ್‌ವರ್ಡ್ ದೃಢೀಕರಿಸಿ',
      'fullName': 'ಪೂರ್ಣ ಹೆಸರು',
      'phone': 'ದೂರವಾಣಿ ಸಂಖ್ಯೆ',
      'forgotPassword': 'ಪಾಸ್‌ವರ್ಡ್ ಮರೆತಿರಾ?',
      'rememberMe': 'ಸೈನ್ ಇನ್ ಆಗಿರಿಸಿ',
      'logout': 'ಲಾಗ್ ಔಟ್',
      'navHome': 'ಮುಖಪುಟ',
      'navHistory': 'ಇತಿಹಾಸ',
      'navScan': 'ಸ್ಕ್ಯಾನ್',
      'navSaved': 'ಉಳಿಸಿದವು',
      'navProfile': 'ಪ್ರೊಫೈಲ್',
      'skip': 'ಬಿಟ್ಟುಬಿಡಿ',
      'next': 'ಮುಂದೆ',
      'getStarted': 'ಪ್ರಾರಂಭಿಸಿ',
      'welcome': 'ಮರಳಿ ಸ್ವಾಗತ',
      'language': 'ಭಾಷೆ',
      'darkMode': 'ಡಾರ್ಕ್ ಮೋಡ್',
    },
    'hi': {
      'appName': 'स्मार्टफूड AI',
      'tagline': 'जानिए आप क्या खाते हैं। सोच-समझकर खरीदें।',
      'login': 'लॉग इन करें',
      'register': 'खाता बनाएं',
      'email': 'ईमेल पता',
      'password': 'पासवर्ड',
      'confirmPassword': 'पासवर्ड की पुष्टि करें',
      'fullName': 'पूरा नाम',
      'phone': 'फ़ोन नंबर',
      'forgotPassword': 'पासवर्ड भूल गए?',
      'rememberMe': 'साइन इन रहें',
      'logout': 'लॉग आउट',
      'navHome': 'होम',
      'navHistory': 'इतिहास',
      'navScan': 'स्कैन',
      'navSaved': 'सहेजे गए',
      'navProfile': 'प्रोफ़ाइल',
      'skip': 'छोड़ें',
      'next': 'आगे',
      'getStarted': 'शुरू करें',
      'welcome': 'वापसी पर स्वागत है',
      'language': 'भाषा',
      'darkMode': 'डार्क मोड',
    },
  };

  String t(String key) {
    return _strings[languageCode]?[key] ?? _strings['en']?[key] ?? key;
  }
}
