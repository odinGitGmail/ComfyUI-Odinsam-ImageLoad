/**
 * 缩放方式决定参数显隐。
 * 默认「按总像素」只留像素数量和分辨率步数；换方式后再露出对应项。
 * Vue 节点不认 input.hidden，匹配口用增删。
 */

import { app } from "../../scripts/app.js";

const MODE_TOTAL = "按总像素";
const MODE_MATCH = "匹配另一张图";

/** 每种缩放方式要露出的控件。缩放算法对所有方式都保留。 */
const MODE_WIDGETS = {
    [MODE_TOTAL]: ["megapixels", "resolution_steps"],
    指定宽高: ["width", "height", "crop"],
    按倍数: ["multiplier"],
    最长边: ["longer_size"],
    最短边: ["shorter_size"],
    只改宽度: ["width"],
    只改高度: ["height"],
    [MODE_MATCH]: ["crop"],
    对齐到倍数: ["multiple"],
};

const CONTROLLED_WIDGETS = [
    "megapixels",
    "resolution_steps",
    "multiplier",
    "width",
    "height",
    "longer_size",
    "shorter_size",
    "multiple",
    "crop",
];

const MATCH_INPUTS = [
    { name: "match", type: "IMAGE" },
    { name: "match_mask", type: "MASK" },
];

/** 显示名。界面读 widget.label，不读内部名。和 nodes.py 的 KIT labels 保持一致。 */
const LABELS = {
    image: "图像",
    scale_mode: "缩放方式",
    scale_method: "缩放算法",
    megapixels: "像素数量",
    resolution_steps: "分辨率步数",
    multiplier: "倍数",
    width: "宽度",
    height: "高度",
    longer_size: "最长边",
    shorter_size: "最短边",
    multiple: "倍数对齐",
    crop: "裁切",
    vae: "VAE",
    conditioning: "条件",
    match: "匹配图像",
    match_mask: "匹配遮罩",
};

/** 算法值仍是官方英文名，这里只改下拉里看到的字。lanczos 不用翻译插件那条误译。 */
const METHOD_LABELS = {
    "nearest-exact": "最近邻",
    bilinear: "双线性",
    area: "区域",
    bicubic: "双三次",
    lanczos: "Lanczos",
};

/**
 * @param {object} node
 */
function applyLabels(node) {
    for (const widget of node.widgets || []) {
        const text = LABELS[widget?.name];
        if (!text) continue;
        widget.label = text;
        widget.displayLabel = text;
    }
    for (const input of node.inputs || []) {
        const text = LABELS[input?.name];
        if (!text) continue;
        input.label = text;
        input.displayLabel = text;
    }
    const method = (node.widgets || []).find((widget) => widget?.name === "scale_method");
    if (!method) return;
    method.options = method.options || {};
    method.options.getOptionLabel = (value) => METHOD_LABELS[value] || value;
}

/**
 * @param {object} widget
 * @param {boolean} shown
 */
function setWidgetShown(widget, shown) {
    if (!widget) return;
    if (!widget.__ilOrigin) {
        widget.__ilOrigin = {
            type: widget.type,
            computeSize: widget.computeSize,
            hasComputeSize: Object.prototype.hasOwnProperty.call(widget, "computeSize"),
        };
    }
    widget.options = widget.options || {};
    if (shown) {
        const origin = widget.__ilOrigin;
        if (
            origin.type &&
            String(widget.type || "").toLowerCase().includes("hidden")
        ) {
            widget.type = origin.type;
        }
        widget.hidden = false;
        widget.options.hidden = false;
        if (origin.hasComputeSize) {
            widget.computeSize = origin.computeSize;
        } else {
            try {
                delete widget.computeSize;
            } catch (_) {
                widget.computeSize = undefined;
            }
        }
        return;
    }
    widget.hidden = true;
    widget.options.hidden = true;
    widget.computeSize = () => [0, -4];
}

/**
 * @param {object} node
 * @param {boolean} shown
 */
function syncMatchInputs(node, shown) {
    const inputs = node.inputs || [];
    for (const spec of MATCH_INPUTS) {
        const index = inputs.findIndex((inp) => inp?.name === spec.name);
        if (shown) {
            if (index >= 0) continue;
            node.addInput?.(spec.name, spec.type);
            continue;
        }
        if (index < 0) continue;
        try {
            if (inputs[index]?.link != null) node.disconnectInput?.(index);
        } catch (_) {
            /* 没有线时断开失败可以忽略 */
        }
        node.removeInput?.(index);
    }
}

/**
 * @param {object} node
 */
function applyScaleVisibility(node) {
    if (!node) return;
    const typeName = node.comfyClass || node.type;
    if (typeName !== "ImageLoad") return;
    const modeWidget = (node.widgets || []).find((widget) => widget?.name === "scale_mode");
    const mode = modeWidget?.value || MODE_TOTAL;
    const shown = new Set(MODE_WIDGETS[mode] || MODE_WIDGETS[MODE_TOTAL]);

    for (const name of CONTROLLED_WIDGETS) {
        const widget = (node.widgets || []).find((item) => item?.name === name);
        setWidgetShown(widget, shown.has(name));
    }
    syncMatchInputs(node, mode === MODE_MATCH);
    applyLabels(node);
    node.setDirtyCanvas?.(true, true);
}

/**
 * @param {object} node
 */
function bindScaleMode(node) {
    const modeWidget = (node.widgets || []).find((widget) => widget?.name === "scale_mode");
    if (!modeWidget || modeWidget.__ilScaleBound) return;
    modeWidget.__ilScaleBound = true;
    const previous = modeWidget.callback;
    modeWidget.callback = function () {
        const result = previous?.apply(this, arguments);
        applyScaleVisibility(node);
        return result;
    };
}

/**
 * @param {object} node
 */
function setupNode(node) {
    if (!node) return;
    const typeName = node.comfyClass || node.type;
    if (typeName !== "ImageLoad") return;
    bindScaleMode(node);
    applyLabels(node);
    applyScaleVisibility(node);
    if (node.__ilScaleRetry) return;
    node.__ilScaleRetry = true;
    for (const delay of [0, 80, 300, 800, 1600]) {
        setTimeout(() => {
            try {
                bindScaleMode(node);
                applyScaleVisibility(node);
            } catch (err) {
                console.warn("[ImageLoad] scale visibility failed", err);
            }
        }, delay);
    }
}

app.registerExtension({
    name: "OdinSam.ImageLoad.ScaleVisibility",

    async nodeCreated(node) {
        setupNode(node);
    },

    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData?.name !== "ImageLoad") return;
        const previous = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function () {
            const result = previous?.apply(this, arguments);
            setupNode(this);
            return result;
        };
    },
});
