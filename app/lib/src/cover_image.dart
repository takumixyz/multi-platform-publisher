import 'package:flutter/widgets.dart';

import 'cover_image_stub.dart'
    if (dart.library.io) 'cover_image_io.dart'
    as impl;
import 'models.dart';

/// Build a display-sized [ImageProvider] for an episode cover without keeping
/// full-resolution cover bytes pinned in memory.
ImageProvider<Object>? coverImageProvider(
  Episode ep,
  String ratio, {
  int? cacheWidth,
  int? cacheHeight,
}) => impl.coverImageProvider(
  ep,
  ratio,
  cacheWidth: cacheWidth,
  cacheHeight: cacheHeight,
);
