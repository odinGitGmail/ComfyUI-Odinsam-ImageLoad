"""图像缩放。公式对齐官方 Resize Image/Mask 与 Scale Image to Total Pixels。"""

from __future__ import annotations

import math

import comfy.utils

MODE_DIMENSIONS = "指定宽高"
MODE_MULTIPLIER = "按倍数"
MODE_LONGER = "最长边"
MODE_SHORTER = "最短边"
MODE_WIDTH = "只改宽度"
MODE_HEIGHT = "只改高度"
MODE_TOTAL_PIXELS = "按总像素"
MODE_MATCH = "匹配另一张图"
MODE_MULTIPLE = "对齐到倍数"

SCALE_MODES = [
    MODE_TOTAL_PIXELS,
    MODE_DIMENSIONS,
    MODE_MULTIPLIER,
    MODE_LONGER,
    MODE_SHORTER,
    MODE_WIDTH,
    MODE_HEIGHT,
    MODE_MATCH,
    MODE_MULTIPLE,
]

SCALE_METHODS = ["nearest-exact", "bilinear", "area", "bicubic", "lanczos"]

CROP_DISABLED = "不裁切"
CROP_CENTER = "居中"
CROP_OPTIONS = [CROP_DISABLED, CROP_CENTER]
_CROP_TO_OFFICIAL = {
    CROP_DISABLED: "disabled",
    CROP_CENTER: "center",
}


def official_crop(crop: str) -> str:
    """界面中文裁切项 → 官方 common_upscale 的 crop 参数。"""
    return _CROP_TO_OFFICIAL.get(crop, "disabled")


def _as_nchw(image):
    return image.movedim(-1, 1)


def _as_nhwc(samples):
    return samples.movedim(1, -1)


def scale_by(image, multiplier: float, method: str):
    samples = _as_nchw(image)
    width = max(1, round(samples.shape[3] * multiplier))
    height = max(1, round(samples.shape[2] * multiplier))
    return _as_nhwc(comfy.utils.common_upscale(samples, width, height, method, "disabled"))


def scale_dimensions(image, width: int, height: int, method: str, crop: str):
    """宽或高为 0 时按另一边等比。两边都是 0 则原图不动。"""
    if width == 0 and height == 0:
        return image
    samples = _as_nchw(image)
    if width == 0:
        width = max(1, round(samples.shape[3] * height / samples.shape[2]))
    elif height == 0:
        height = max(1, round(samples.shape[2] * width / samples.shape[3]))
    return _as_nhwc(
        comfy.utils.common_upscale(samples, int(width), int(height), method, official_crop(crop))
    )


def scale_longer(image, longer_size: int, method: str):
    samples = _as_nchw(image)
    width = samples.shape[3]
    height = samples.shape[2]
    if height > width:
        width = round((width / height) * longer_size)
        height = longer_size
    elif width > height:
        height = round((height / width) * longer_size)
        width = longer_size
    else:
        height = longer_size
        width = longer_size
    return _as_nhwc(
        comfy.utils.common_upscale(samples, max(1, int(width)), max(1, int(height)), method, "disabled")
    )


def scale_shorter(image, shorter_size: int, method: str):
    samples = _as_nchw(image)
    width = samples.shape[3]
    height = samples.shape[2]
    if height < width:
        width = round((width / height) * shorter_size)
        height = shorter_size
    elif width < height:
        height = round((height / width) * shorter_size)
        width = shorter_size
    else:
        height = shorter_size
        width = shorter_size
    return _as_nhwc(
        comfy.utils.common_upscale(samples, max(1, int(width)), max(1, int(height)), method, "disabled")
    )


def scale_total_pixels(image, megapixels: float, method: str, resolution_steps: int):
    """总像素 = 像素数量 × 1024 × 1024，宽高再按分辨率步数取整。"""
    samples = _as_nchw(image)
    steps = max(1, int(resolution_steps))
    total = float(megapixels) * 1024 * 1024
    scale = math.sqrt(total / (samples.shape[3] * samples.shape[2]))
    width = round(samples.shape[3] * scale / steps) * steps
    height = round(samples.shape[2] * scale / steps) * steps
    width = max(steps, int(width))
    height = max(steps, int(height))
    return _as_nhwc(comfy.utils.common_upscale(samples, width, height, method, "disabled"))


def scale_match(image, match, method: str, crop: str):
    """缩到另一张图或遮罩的宽高。图像为 NHWC，遮罩为 NHW。"""
    if match is None:
        raise RuntimeError("缩放方式为「匹配另一张图」但未接匹配图像或匹配遮罩。")
    if match.ndim == 4:
        height, width = int(match.shape[1]), int(match.shape[2])
    else:
        height, width = int(match.shape[-2]), int(match.shape[-1])
    samples = _as_nchw(image)
    return _as_nhwc(
        comfy.utils.common_upscale(samples, max(1, width), max(1, height), method, official_crop(crop))
    )


def scale_to_multiple(image, multiple: int, method: str):
    """缩放到宽高都能被该倍数整除，多余部分居中裁掉。倍数 ≤ 1 时原图不动。"""
    multiple = int(multiple)
    if multiple <= 1:
        return image
    height = int(image.shape[1])
    width = int(image.shape[2])
    target_w = (width // multiple) * multiple
    target_h = (height // multiple) * multiple
    if target_w == 0 or target_h == 0:
        return image
    if target_w == width and target_h == height:
        return image
    s_w = target_w / width
    s_h = target_h / height
    if s_w >= s_h:
        scaled_w = target_w
        scaled_h = int(math.ceil(height * s_w))
        if scaled_h < target_h:
            scaled_h = target_h
    else:
        scaled_h = target_h
        scaled_w = int(math.ceil(width * s_h))
        if scaled_w < target_w:
            scaled_w = target_w
    samples = _as_nchw(image)
    scaled = comfy.utils.common_upscale(samples, int(scaled_w), int(scaled_h), method, "disabled")
    scaled = _as_nhwc(scaled)
    x0 = (scaled_w - target_w) // 2
    y0 = (scaled_h - target_h) // 2
    return scaled[:, y0 : y0 + target_h, x0 : x0 + target_w, :]


def apply_scale(
    image,
    scale_mode: str,
    scale_method: str,
    *,
    megapixels: float,
    resolution_steps: int,
    multiplier: float,
    width: int,
    height: int,
    longer_size: int,
    shorter_size: int,
    multiple: int,
    crop: str,
    match=None,
    match_mask=None,
):
    """按缩放方式处理。匹配模式优先用图像，没有图像时用遮罩。"""
    if scale_mode == MODE_TOTAL_PIXELS:
        return scale_total_pixels(image, megapixels, scale_method, resolution_steps)
    if scale_mode == MODE_DIMENSIONS:
        return scale_dimensions(image, width, height, scale_method, crop)
    if scale_mode == MODE_MULTIPLIER:
        return scale_by(image, multiplier, scale_method)
    if scale_mode == MODE_LONGER:
        return scale_longer(image, longer_size, scale_method)
    if scale_mode == MODE_SHORTER:
        return scale_shorter(image, shorter_size, scale_method)
    if scale_mode == MODE_WIDTH:
        return scale_dimensions(image, width, 0, scale_method, CROP_DISABLED)
    if scale_mode == MODE_HEIGHT:
        return scale_dimensions(image, 0, height, scale_method, CROP_DISABLED)
    if scale_mode == MODE_MATCH:
        return scale_match(image, match if match is not None else match_mask, scale_method, crop)
    if scale_mode == MODE_MULTIPLE:
        return scale_to_multiple(image, multiple, scale_method)
    raise RuntimeError(f"未知的缩放方式：{scale_mode}")
