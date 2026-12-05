import 'dart:async';

import 'package:geolocator/geolocator.dart';

class GpsFix {
  final double latitude;
  final double longitude;
  final double accuracyMetres;
  const GpsFix(this.latitude, this.longitude, this.accuracyMetres);
}

/// A problem the agent can understand and act on.
class LocationFailure implements Exception {
  final String message;

  /// True when the fix is in the phone's Settings app.
  final bool openSettings;
  const LocationFailure(this.message, {this.openSettings = false});

  @override
  String toString() => message;
}

/// GPS works without internet, so coordinates can be recorded offline.
class LocationService {
  Future<GpsFix> currentPosition() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      throw const LocationFailure('Location is turned off. Turn on GPS and try again.', openSettings: true);
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied) {
      throw const LocationFailure('Location permission was not given.');
    }
    if (permission == LocationPermission.deniedForever) {
      throw const LocationFailure(
          'Location permission is blocked. Allow it for Agri-Tech in the phone settings.',
          openSettings: true);
    }
    try {
      final position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 30),
        ),
      );
      return GpsFix(position.latitude, position.longitude, position.accuracy);
    } on TimeoutException {
      throw const LocationFailure('Could not get a GPS fix. Move to open sky and try again.');
    } on LocationServiceDisabledException {
      throw const LocationFailure('Location is turned off. Turn on GPS and try again.', openSettings: true);
    }
  }

  Future<void> openSettings() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      await Geolocator.openLocationSettings();
    } else {
      await Geolocator.openAppSettings();
    }
  }
}
