"""图像加载：加载、官方缩放、VAE 编码。图像、正向条件、Latent 三个出口都保留。"""

from __future__ import annotations

import os

import folder_paths
import node_helpers
import nodes

from .kit_bridge import embed_kit_config
from .scaling import (
    CROP_DISABLED,
    CROP_OPTIONS,
    MODE_DIMENSIONS,
    MODE_HEIGHT,
    MODE_LONGER,
    MODE_MATCH,
    MODE_MULTIPLE,
    MODE_MULTIPLIER,
    MODE_SHORTER,
    MODE_TOTAL_PIXELS,
    MODE_WIDTH,
    SCALE_METHODS,
    SCALE_MODES,
    apply_scale,
)

_MAX_RESOLUTION = nodes.MAX_RESOLUTION

_KIT_CONFIG = {
    "version": 1,
    "labels": {
        "image": "图像",
        "scale_mode": "缩放方式",
        "scale_method": "缩放算法",
        "megapixels": "像素数量",
        "resolution_steps": "分辨率步数",
        "multiplier": "倍数",
        "width": "宽度",
        "height": "高度",
        "longer_size": "最长边",
        "shorter_size": "最短边",
        "multiple": "倍数对齐",
        "crop": "裁切",
        "vae": "VAE",
        "conditioning": "条件",
        "match": "匹配图像",
        "match_mask": "匹配遮罩",
    },
    "sections": [],
    "visibility": [
        {
            "watch": "scale_mode",
            "equals": [MODE_TOTAL_PIXELS],
            "showWidgets": ["megapixels", "resolution_steps"],
        },
        {
            "watch": "scale_mode",
            "equals": [MODE_DIMENSIONS],
            "showWidgets": ["width", "height", "crop"],
        },
        {
            "watch": "scale_mode",
            "equals": [MODE_MULTIPLIER],
            "showWidgets": ["multiplier"],
        },
        {
            "watch": "scale_mode",
            "equals": [MODE_LONGER],
            "showWidgets": ["longer_size"],
        },
        {
            "watch": "scale_mode",
            "equals": [MODE_SHORTER],
            "showWidgets": ["shorter_size"],
        },
        {
            "watch": "scale_mode",
            "equals": [MODE_WIDTH],
            "showWidgets": ["width"],
        },
        {
            "watch": "scale_mode",
            "equals": [MODE_HEIGHT],
            "showWidgets": ["height"],
        },
        {
            "watch": "scale_mode",
            "equals": [MODE_MATCH],
            "showWidgets": ["crop"],
            "showInputs": ["match", "match_mask"],
        },
        {
            "watch": "scale_mode",
            "equals": [MODE_MULTIPLE],
            "showWidgets": ["multiple"],
        },
    ],
    # KIT 默认锁高度。free 表示这个节点的高度交给用户，KIT 不收回。
    "size": {"height": "free"},
    # 官方加载图像预览的控件名。皮肤开启时，多余高度进这张预览，不进参数行。
    "grow": {"widgets": ["$$canvas-image-preview"], "minHeight": 220},
}


def list_input_images():
    """input 目录里的图像文件。没有文件时给一个空项，避免下拉无法创建。"""
    input_dir = folder_paths.get_input_directory()
    files = [
        f
        for f in os.listdir(input_dir)
        if os.path.isfile(os.path.join(input_dir, f))
    ]
    files = folder_paths.filter_files_content_types(files, ["image"])
    files = sorted(files)
    return files or [""]


class ImageLoad:
    """加载一张图，按所选方式缩放后做 VAE。图像、条件、Latent 三个输出口始终都在。"""

    CATEGORY = "OdinSam/ImageLoad"
    SEARCH_ALIASES = ["odinsam", "image load", "load image"]
    RETURN_TYPES = ("CONDITIONING", "LATENT", "IMAGE")
    RETURN_NAMES = ("正向条件", "Latent", "图像")
    FUNCTION = "encode"
    DESCRIPTION = embed_kit_config(
        "OdinSam 图像加载：从 input 目录加载图像，按官方缩放方式处理，再用外接 VAE 编码。"
        "没有提示词。条件口可接 CLIP 文本编码、另一个图像加载的正向条件，或官方参考 Latent 的条件。"
        "接了条件时，正向条件会把这张图的 Latent 追加进去；没接时正向条件为空。"
        "Latent 口始终是这张图编码后的结果，可直接接采样器。"
        "图像口是缩放后的图像，可接到图像对比等需要图像输入的节点。"
        "可选安装 OdinSamKit（最低>=0.2.60）获得中文标签、缩放参数显隐。"
        "本节点声明 size.height 为 free：KIT 不收回高度。"
        "grow 指向官方预览控件 $$canvas-image-preview：拉高时参数行不变，变高的是底部那一张预览。",
        _KIT_CONFIG,
    )

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": (list_input_images(), {"image_upload": True}),
                "scale_mode": (SCALE_MODES, {"default": MODE_TOTAL_PIXELS}),
                "scale_method": (SCALE_METHODS, {"default": "lanczos"}),
                "megapixels": (
                    "FLOAT",
                    {"default": 1.0, "min": 0.01, "max": 16.0, "step": 0.01},
                ),
                "resolution_steps": ("INT", {"default": 1, "min": 1, "max": 256, "step": 1}),
                "multiplier": (
                    "FLOAT",
                    {"default": 1.0, "min": 0.01, "max": 8.0, "step": 0.01},
                ),
                "width": ("INT", {"default": 512, "min": 0, "max": _MAX_RESOLUTION, "step": 1}),
                "height": ("INT", {"default": 512, "min": 0, "max": _MAX_RESOLUTION, "step": 1}),
                "longer_size": (
                    "INT",
                    {"default": 512, "min": 0, "max": _MAX_RESOLUTION, "step": 1},
                ),
                "shorter_size": (
                    "INT",
                    {"default": 512, "min": 0, "max": _MAX_RESOLUTION, "step": 1},
                ),
                "multiple": ("INT", {"default": 8, "min": 1, "max": _MAX_RESOLUTION, "step": 1}),
                "crop": (CROP_OPTIONS, {"default": CROP_DISABLED}),
                "vae": ("VAE",),
            },
            "optional": {
                "conditioning": ("CONDITIONING",),
                "match": ("IMAGE",),
                "match_mask": ("MASK",),
            },
        }

    @classmethod
    def IS_CHANGED(cls, image, **_kwargs):
        return nodes.LoadImage.IS_CHANGED(image)

    @classmethod
    def VALIDATE_INPUTS(cls, image, **_kwargs):
        return nodes.LoadImage.VALIDATE_INPUTS(image)

    def encode(
        self,
        image,
        scale_mode,
        scale_method,
        megapixels,
        resolution_steps,
        multiplier,
        width,
        height,
        longer_size,
        shorter_size,
        multiple,
        crop,
        vae,
        conditioning=None,
        match=None,
        match_mask=None,
    ):
        if vae is None:
            raise RuntimeError("VAE 无效：请外接 VAE。")

        pixels, _mask = nodes.LoadImage().load_image(image)
        scaled = apply_scale(
            pixels,
            scale_mode,
            scale_method,
            megapixels=megapixels,
            resolution_steps=resolution_steps,
            multiplier=multiplier,
            width=width,
            height=height,
            longer_size=longer_size,
            shorter_size=shorter_size,
            multiple=multiple,
            crop=crop,
            match=match,
            match_mask=match_mask,
        )
        samples = vae.encode(scaled[:, :, :, :3])
        latent = {"samples": samples}

        if conditioning is None:
            positive = []
        else:
            positive = node_helpers.conditioning_set_values(
                conditioning,
                {"reference_latents": [samples]},
                append=True,
            )
        return (positive, latent, scaled)


NODE_CLASS_MAPPINGS = {"ImageLoad": ImageLoad}
NODE_DISPLAY_NAME_MAPPINGS = {"ImageLoad": "图像加载 (OdinSam)"}
