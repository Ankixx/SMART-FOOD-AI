class CustomerUser {
  final String id;
  final String name;
  final String email;
  final String phone;
  final String role;
  final bool isEmailVerified;
  final String preferredLanguage;

  const CustomerUser({
    required this.id,
    required this.name,
    required this.email,
    required this.phone,
    required this.role,
    required this.isEmailVerified,
    required this.preferredLanguage,
  });

  factory CustomerUser.fromJson(Map<String, dynamic> json) {
    return CustomerUser(
      id: json['id'] as String,
      name: json['name'] as String,
      email: json['email'] as String,
      phone: json['phone'] as String,
      role: json['role'] as String? ?? 'customer',
      isEmailVerified: json['is_email_verified'] as bool? ?? false,
      preferredLanguage: json['preferred_language'] as String? ?? 'en',
    );
  }
}

class AuthSession {
  final String accessToken;
  final String refreshToken;
  final CustomerUser user;

  const AuthSession({
    required this.accessToken,
    required this.refreshToken,
    required this.user,
  });

  factory AuthSession.fromJson(Map<String, dynamic> json) {
    return AuthSession(
      accessToken: json['access_token'] as String,
      refreshToken: json['refresh_token'] as String,
      user: CustomerUser.fromJson(json['user'] as Map<String, dynamic>),
    );
  }
}
