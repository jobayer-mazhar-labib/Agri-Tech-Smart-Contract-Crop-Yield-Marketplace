import 'dart:io';

import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

/// Keeps crop photos in the app's private documents folder, so they survive
/// app restarts and are not visible to other apps.
class PhotoStorage {
  Future<Directory> _folder() async {
    final documents = await getApplicationDocumentsDirectory();
    final folder = Directory(p.join(documents.path, 'batch_photos'));
    if (!folder.existsSync()) folder.createSync(recursive: true);
    return folder;
  }

  /// Compress the camera's picture (long side about 1600 px, JPEG quality 80)
  /// and store it under the photo's client_uuid. Smaller files upload faster
  /// on rural mobile data. Returns the path of the stored file.
  Future<String> importCapturedPhoto(String capturedPath, String photoClientUuid) async {
    final target = p.join((await _folder()).path, '$photoClientUuid.jpg');
    try {
      final compressed = await FlutterImageCompress.compressAndGetFile(
        capturedPath,
        target,
        quality: 80,
        minWidth: 1600,
        minHeight: 1600,
        format: CompressFormat.jpeg,
      );
      if (compressed != null && File(compressed.path).existsSync()) {
        _tryDelete(capturedPath);
        return compressed.path;
      }
    } catch (_) {
      // Compression is a nice-to-have. Fall through and keep the original.
    }
    await File(capturedPath).copy(target);
    _tryDelete(capturedPath);
    return target;
  }

  void deleteFile(String? path) {
    if (path != null) _tryDelete(path);
  }

  void _tryDelete(String path) {
    try {
      final file = File(path);
      if (file.existsSync()) file.deleteSync();
    } catch (_) {
      // A leftover temp file is harmless.
    }
  }
}
