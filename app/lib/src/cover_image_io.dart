import 'dart:io';

import 'package:flutter/widgets.dart';

import 'fs_io.dart' show LazyCoverBytesMap;
import 'models.dart';

ImageProvider<Object> _resizeCover(
  ImageProvider<Object> provider,
  int? cacheWidth,
  int? cacheHeight,
) {
  if (cacheWidth == null && cacheHeight == null) return provider;
  return ResizeImage(
    provider,
    width: cacheWidth,
    height: cacheHeight,
    policy: ResizeImagePolicy.fit,
  );
}

ImageProvider<Object>? coverImageProvider(
  Episode ep,
  String ratio, {
  int? cacheWidth,
  int? cacheHeight,
}) {
  // Real scanned episodes use LazyCoverBytesMap so cover bytes never sit in RAM.
  if (ep.coverBytes is LazyCoverBytesMap) {
    final path = ep.covers[ratio];
    if (path != null && path.isNotEmpty) {
      return _resizeCover(FileImage(File(path)), cacheWidth, cacheHeight);
    }
    return null;
  }
  // Demo/test episodes carrying eager in-memory bytes use MemoryImage directly.
  final bytes = ep.coverBytes[ratio];
  if (bytes != null && bytes.isNotEmpty) {
    return _resizeCover(MemoryImage(bytes), cacheWidth, cacheHeight);
  }
  if (!ep.path.startsWith('示例数据')) {
    final path = ep.covers[ratio];
    if (path != null && path.isNotEmpty) {
      return _resizeCover(FileImage(File(path)), cacheWidth, cacheHeight);
    }
  }
  return null;
}
