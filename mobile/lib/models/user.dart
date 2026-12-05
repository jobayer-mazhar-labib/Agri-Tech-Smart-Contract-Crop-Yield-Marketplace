/// The logged-in field agent, as returned by POST /auth/login/ and GET /auth/me/.
class AppUser {
  final int id;
  final String username;
  final String fullName;
  final String email;
  final String phone;
  final String role;
  final String region;

  /// pending | approved | rejected | suspended
  final String approvalStatus;

  const AppUser({
    required this.id,
    required this.username,
    required this.fullName,
    required this.email,
    required this.phone,
    required this.role,
    required this.region,
    required this.approvalStatus,
  });

  String get displayName => fullName.isNotEmpty ? fullName : username;
  bool get isAgent => role == 'agent';
  bool get isApproved => approvalStatus == 'approved';

  factory AppUser.fromJson(Map<String, dynamic> json) {
    final profile = (json['agent_profile'] as Map<String, dynamic>?) ?? const {};
    return AppUser(
      id: json['id'] as int,
      username: (json['username'] ?? '') as String,
      fullName: (json['full_name'] ?? '') as String,
      email: (json['email'] ?? '') as String,
      phone: (json['phone'] ?? '') as String,
      role: (json['role'] ?? '') as String,
      region: (profile['region'] ?? '') as String,
      approvalStatus: (profile['approval_status'] ?? '') as String,
    );
  }

  /// Same shape as the server sends, so one parser handles both.
  Map<String, dynamic> toJson() => {
        'id': id,
        'username': username,
        'full_name': fullName,
        'email': email,
        'phone': phone,
        'role': role,
        'agent_profile': {'region': region, 'approval_status': approvalStatus},
      };
}
