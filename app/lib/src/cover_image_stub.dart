import 'package:flutter/widgets.dart';

import 'models.dart';

ImageProvider<Object>? coverImageProvider(
  Episode ep,
  String ratio, {
  int? cacheWidth,
  int? cacheHeight,
}) {
  final bytes = ep.coverBytes[ratio];
  if (bytes == null || bytes.isEmpty) return null;
  final provider = MemoryImage(bytes);
  if (cacheWidth == null && cacheHeight == null) return provider;
  return ResizeImage(
    provider,
    width: cacheWidth,
    height: cacheHeight,
    policy: ResizeImagePolicy.fit,
  );
}
