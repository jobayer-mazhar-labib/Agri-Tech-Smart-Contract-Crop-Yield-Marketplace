import 'dart:io';

import 'package:camera/camera.dart';
import 'package:flutter/material.dart';

/// Full-screen camera: take a photo, look at it, then "Use photo" or "Retake".
/// Returns the path of the captured file (a temporary file) or null if cancelled.
class CameraScreen extends StatefulWidget {
  const CameraScreen({super.key});

  @override
  State<CameraScreen> createState() => _CameraScreenState();
}

class _CameraScreenState extends State<CameraScreen> with WidgetsBindingObserver {
  CameraController? _controller;
  String? _error;
  String? _capturedPath;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _startCamera();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _controller?.dispose();
    super.dispose();
  }

  /// Android takes the camera away when the app goes to the background, so
  /// release it then and open it again on return.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final controller = _controller;
    if (state == AppLifecycleState.inactive || state == AppLifecycleState.paused) {
      _controller = null;
      controller?.dispose();
      if (mounted) setState(() {});
    } else if (state == AppLifecycleState.resumed && _controller == null && _capturedPath == null) {
      _startCamera();
    }
  }

  Future<void> _startCamera() async {
    setState(() => _error = null);
    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) {
        setState(() => _error = 'This device has no camera.');
        return;
      }
      final back = cameras.firstWhere(
        (camera) => camera.lensDirection == CameraLensDirection.back,
        orElse: () => cameras.first,
      );
      final controller = CameraController(
        back,
        ResolutionPreset.high,
        enableAudio: false, // photos only: no microphone permission needed
        imageFormatGroup: ImageFormatGroup.jpeg,
      );
      await controller.initialize();
      if (!mounted) {
        await controller.dispose();
        return;
      }
      setState(() => _controller = controller);
    } on CameraException catch (error) {
      if (!mounted) return;
      setState(() => _error = switch (error.code) {
            'CameraAccessDenied' ||
            'CameraAccessDeniedWithoutPrompt' ||
            'CameraAccessRestricted' =>
              'Camera permission was not given. Allow the camera for Agri-Tech in the phone settings, then try again.',
            _ => 'The camera could not be started (${error.code}).',
          });
    }
  }

  Future<void> _capture() async {
    final controller = _controller;
    if (controller == null || !controller.value.isInitialized || _busy) return;
    setState(() => _busy = true);
    try {
      final file = await controller.takePicture();
      if (!mounted) return;
      setState(() => _capturedPath = file.path);
    } on CameraException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Could not take the photo (${error.code}). Try again.')));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _retake() {
    final path = _capturedPath;
    if (path != null) {
      try {
        File(path).deleteSync();
      } catch (_) {/* temp file: ignore */}
    }
    setState(() => _capturedPath = null);
    if (_controller == null) _startCamera();
  }

  @override
  Widget build(BuildContext context) {
    final captured = _capturedPath;
    final controller = _controller;
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        title: Text(captured == null ? 'Take crop photo' : 'Check the photo'),
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: Center(
                child: captured != null
                    ? Image.file(File(captured), fit: BoxFit.contain)
                    : _error != null
                        ? Padding(
                            padding: const EdgeInsets.all(24),
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const Icon(Icons.no_photography_outlined, color: Colors.white, size: 56),
                                const SizedBox(height: 16),
                                Text(_error!,
                                    style: const TextStyle(color: Colors.white), textAlign: TextAlign.center),
                                const SizedBox(height: 16),
                                OutlinedButton(
                                  style: OutlinedButton.styleFrom(
                                      foregroundColor: Colors.white, minimumSize: const Size(160, 48)),
                                  onPressed: _startCamera,
                                  child: const Text('Try again'),
                                ),
                              ],
                            ),
                          )
                        : (controller == null || !controller.value.isInitialized)
                            ? const CircularProgressIndicator(color: Colors.white)
                            : CameraPreview(controller),
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(20),
              child: captured != null
                  ? Row(
                      children: [
                        Expanded(
                          child: OutlinedButton.icon(
                            style: OutlinedButton.styleFrom(foregroundColor: Colors.white),
                            onPressed: _retake,
                            icon: const Icon(Icons.refresh),
                            label: const Text('Retake'),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: FilledButton.icon(
                            onPressed: () => Navigator.of(context).pop(captured),
                            icon: const Icon(Icons.check),
                            label: const Text('Use photo'),
                          ),
                        ),
                      ],
                    )
                  : Column(
                      children: [
                        const Text('Fill the frame with the leaves or produce, in good light.',
                            style: TextStyle(color: Colors.white70), textAlign: TextAlign.center),
                        const SizedBox(height: 12),
                        Semantics(
                          button: true,
                          label: 'Take photo',
                          child: InkWell(
                            customBorder: const CircleBorder(),
                            onTap: (controller == null || _busy) ? null : _capture,
                            child: Container(
                              width: 76,
                              height: 76,
                              decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                color: _busy ? Colors.white38 : Colors.white,
                                border: Border.all(color: Colors.white54, width: 4),
                              ),
                              child: _busy
                                  ? const Padding(
                                      padding: EdgeInsets.all(22), child: CircularProgressIndicator(strokeWidth: 3))
                                  : const Icon(Icons.camera_alt, color: Colors.black87, size: 32),
                            ),
                          ),
                        ),
                      ],
                    ),
            ),
          ],
        ),
      ),
    );
  }
}
