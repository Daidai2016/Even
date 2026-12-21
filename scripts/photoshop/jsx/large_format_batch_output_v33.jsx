//@target photoshop
app.bringToFront();

// 大画面批量输出助手 V33.0.0
// Photoshop 2022–2026、Beta，Windows / macOS。其他较新版本沿用兼容提醒。
// 原像素不重采样，分辨率除以 10。交付说明按整数厘米分组。
// JPG 品质 12、基线标准。TIFF 保存可见合成图，LZW 压缩，保留透明。

function decodeFileName(file) {
    try {
        return File.decode(file.name);
    } catch (e) {
        return file.name;
    }
}

function getChinaTime() {
    var d = new Date();
    function zero(n) {
        return n < 10 ? "0" + n : n;
    }
    return d.getFullYear() + "年" + zero(d.getMonth() + 1) + "月" + zero(d.getDate()) +
        "日 " + zero(d.getHours()) + ":" + zero(d.getMinutes()) + ":" + zero(d.getSeconds());
}

function getColorMode(doc) {
    switch (doc.mode) {
        case DocumentMode.CMYK:
            return "CMYK";
        case DocumentMode.RGB:
            return "RGB";
        case DocumentMode.GRAYSCALE:
            return "灰度";
        case DocumentMode.INDEXEDCOLOR:
            return "索引颜色";
        case DocumentMode.LAB:
            return "Lab";
        case DocumentMode.BITMAP:
            return "位图";
        case DocumentMode.MULTICHANNEL:
            return "多通道";
        default:
            return "未知";
    }
}

function getICCProfile(doc) {
    try {
        app.activeDocument = doc;
        var profile = stringIDToTypeID("profile");
        var ref = new ActionReference();
        ref.putProperty(charIDToTypeID("Prpr"), profile);
        ref.putEnumerated(charIDToTypeID("Dcmn"), charIDToTypeID("Ordn"), charIDToTypeID("Trgt"));
        var desc = executeActionGet(ref);
        return desc.hasKey(profile) ? desc.getString(profile) : "未嵌入ICC";
    } catch (e) {
        return "ICC读取失败";
    }
}

function selectFolder(title) {
    return Folder.selectDialog(title);
}

function updateProgress(current, total, name) {
    try {
        app.updateProgress(current, total);
    } catch (e) {}
    v28SetProgressText("正在处理：" + current + " / " + total + "\n" + name);
}

// Photoshop 版本、系统及路径兼容
var V28_MIN_PHOTOSHOP_MAJOR = 23;
var V28_MAX_PHOTOSHOP_MAJOR = 27;

function v28SingleLine(value) {
    return String(value || "").replace(/[\r\n]+/g, " ");
}

function v28SetProgressText(message) {
    try {
        app.changeProgressText(message);
        return;
    } catch (changeProgressError) {}

    try {
        app.updateStatusBarMessage(message);
    } catch (statusBarError) {}
}

function v28JoinPath(parent, leafName) {
    var base = "";
    var encodedLeaf = String(leafName);

    try {
        base = parent.absoluteURI;
    } catch (absoluteURIError) {}

    if (!base) {
        base = String(parent);
    }

    try {
        encodedLeaf = File.encode(encodedLeaf);
    } catch (encodeError) {
        try {
            encodedLeaf = encodeURIComponent(encodedLeaf);
        } catch (fallbackEncodeError) {}
    }

    if (base.charAt(base.length - 1) != "/") {
        base += "/";
    }

    return base + encodedLeaf;
}

function v28PhotoshopLabel(major, isBeta) {
    if (isBeta) {
        return "Adobe Photoshop Beta";
    }

    switch (major) {
        case 23:
            return "Adobe Photoshop 2022";
        case 24:
            return "Adobe Photoshop 2023";
        case 25:
            return "Adobe Photoshop 2024";
        case 26:
            return "Adobe Photoshop 2025";
        case 27:
            return "Adobe Photoshop 2026";
        default:
            return "Adobe Photoshop";
    }
}

function v28ProcessorLabel(isMac, osText) {
    if (!isMac) {
        return "由Photoshop运行时管理";
    }

    var systemInformation = osText || "";

    try {
        if (app.systemInformation !== undefined) {
            systemInformation += " " + String(app.systemInformation);
        }
    } catch (systemInformationError) {}

    if (/apple\s*m\d|apple silicon|arm64|aarch64/i.test(systemInformation)) {
        return "Apple Silicon";
    }

    if (/intel/i.test(systemInformation)) {
        return "Intel";
    }

    if (/x86_64|x64/i.test(systemInformation)) {
        return "Intel / Rosetta";
    }

    return "Intel / Apple Silicon通用（未识别具体架构）";
}

function v28InspectEnvironment() {
    var appName = "";
    var appPath = "";
    var version = "";
    var osText = "";
    var fileSystem = "";

    try {
        appName = String(app.name);
    } catch (appNameError) {}

    try {
        appPath = String(app.path.fsName);
    } catch (appPathError) {}

    try {
        version = String(app.version);
    } catch (versionError) {}

    try {
        osText = String($.os);
    } catch (osError) {}

    try {
        fileSystem = String(File.fs);
    } catch (fileSystemError) {}

    var major = parseInt(version.split(".")[0], 10);

    if (isNaN(major)) {
        major = 0;
    }

    var identity = appName + " " + appPath;
    var isPhotoshop = /photoshop/i.test(identity);
    var isBeta = /beta/i.test(identity);
    var isMac = /mac/i.test(osText) || /mac/i.test(fileSystem);
    var isWindows = /win/i.test(osText) || /win/i.test(fileSystem);
    var canRun = isPhotoshop && !(major > 0 && major < V28_MIN_PHOTOSHOP_MAJOR);
    var warning = "";
    var compatibilityStatus = "已纳入兼容范围";

    if (!isPhotoshop) {
        warning = "当前宿主不是Adobe Photoshop。";
        compatibilityStatus = "不支持";
    } else if (major > 0 && major < V28_MIN_PHOTOSHOP_MAJOR) {
        warning = "Photoshop版本低于2022（23.x）。";
        compatibilityStatus = "不支持";
    } else if (major === 0) {
        warning = "无法识别Photoshop版本，将按兼容模式继续。";
        compatibilityStatus = "版本未识别";
    } else if (major > V28_MAX_PHOTOSHOP_MAJOR) {
        warning = isBeta ?
            "当前Photoshop Beta主版本高于2026范围，将按兼容模式继续。" :
            "当前Photoshop版本高于已验证范围，将按兼容模式继续。";
        compatibilityStatus = isBeta ?
            "Beta兼容模式" : "新版本兼容模式";
    }

    if (!isMac && !isWindows) {
        warning += (warning ? " " : "") +
            "无法识别操作系统，将使用Adobe跨平台文件接口。";
        compatibilityStatus = compatibilityStatus == "已纳入兼容范围" ?
            "平台未识别" : compatibilityStatus;
    }

    return {
        appName: appName || "Adobe Photoshop",
        appVersion: version || "未知",
        productLabel: v28PhotoshopLabel(major, isBeta),
        major: major,
        isBeta: isBeta,
        isMac: isMac,
        isWindows: isWindows,
        osLabel: isMac ? "macOS" : (isWindows ? "Windows" : "未知系统"),
        osText: v28SingleLine(osText),
        processorLabel: v28ProcessorLabel(isMac, osText),
        compatibilityStatus: compatibilityStatus,
        warning: warning,
        canRun: canRun
    };
}

function v28ValidateEnvironment(environment) {
    if (environment.canRun) {
        return true;
    }

    alert(
        "当前运行环境不受支持，批处理尚未开始。\n\n" +
        "支持范围：Adobe Photoshop 2022-2026及Photoshop Beta\n" +
        "当前环境：" + environment.appName + " " +
        environment.appVersion + "\n\n" +
        environment.warning
    );

    return false;
}

function v28BuildEnvironmentText(environment) {
    if (!environment) {
        return "运行环境：\n  未记录\n\n";
    }

    var text = "运行环境：\n";
    text += "  应用：" + environment.productLabel + "\n";
    text += "  版本：" + environment.appVersion + "\n";
    text += "  系统：" + environment.osLabel;

    if (environment.osText) {
        text += "（" + environment.osText + "）";
    }

    text += "\n";
    text += "  处理器：" + environment.processorLabel + "\n";
    text += "  兼容状态：" + environment.compatibilityStatus + "\n\n";

    return text;
}

// V27生产核心保留，由V28兼容层调用。

function v27ErrorText(e) {
    var text = "未知错误";

    try {
        if (e && e.message) {
            text = e.message;
        } else if (e) {
            text = String(e);
        }

        if (e && e.number !== undefined) {
            text += "（错误编号：" + e.number + "）";
        }

        if (e && e.line !== undefined) {
            text += "（脚本行：" + e.line + "）";
        }
    } catch (ignore) {}

    return text;
}

function v27AddAnomaly(list, type, fileName, reason) {
    var safeType = type || "其他异常";
    var safeFileName = fileName || "批处理任务";
    var safeReason = reason || "未知原因";

    for (var i = 0; i < list.length; i++) {
        if (
            list[i].type == safeType &&
            list[i].fileName == safeFileName &&
            list[i].reason == safeReason
        ) {
            return;
        }
    }

    list.push({
        type: safeType,
        fileName: safeFileName,
        reason: safeReason
    });
}

function v27DecodeName(value) {
    try {
        return File.decode(String(value));
    } catch (fileDecodeError) {
        try {
            return decodeURIComponent(value);
        } catch (uriDecodeError) {
            return value;
        }
    }
}

function v27DateStamp() {
    var d = new Date();

    function pad(n) {
        return n < 10 ? "0" + n : String(n);
    }

    return String(d.getFullYear()) + pad(d.getMonth() + 1) + pad(d.getDate());
}

function v27SanitizeFilePart(text) {
    return String(text).replace(/[\\\/:*?"<>|]/g, "_");
}

function v27ProjectName(folder) {
    var original = v27DecodeName(folder.name);
    var name = original;
    var previous = "";

    name = name.replace(/^\s*\d{8}[\s_\-]*/, "");

    do {
        previous = name;
        name = name.replace(/[\s_\-]+v\d+(?:\.\d+)*$/i, "");
        name = name.replace(/[\s_\-]+(?:制作文件|输出文件|交付文件|转曲|定稿)$/i, "");
        name = name.replace(/^\s+|\s+$/g, "");
    } while (name != previous);

    if (!name) {
        name = original;
    }

    return v27SanitizeFilePart(name);
}

function v27BaseName(decodedName) {
    return v27SanitizeFilePart(
        decodedName.replace(/\.(?:tif|tiff|jpg|jpeg)$/i, "")
    );
}

function v27OutputExtension(file) {
    return /\.jpe?g$/i.test(file.name) ? ".jpg" : ".tif";
}

function v27GetProductionFiles(folder) {
    var files = folder.getFiles(function(f) {
        if (!(f instanceof File)) {
            return false;
        }

        var decodedName = decodeFileName(f);

        if (/^\._/.test(decodedName)) {
            return false;
        }

        return /\.(?:tif|tiff|jpg|jpeg)$/i.test(decodedName);
    });

    if (!files) {
        return [];
    }

    // 只在排序前解码一次，保持原有比较方式和 File 返回类型。
    var entries = [];
    var i;
    for (i = 0; i < files.length; i++) {
        entries.push({
            file: files[i],
            sortKey: decodeFileName(files[i]).toLowerCase()
        });
    }
    entries.sort(function(a, b) {
        return a.sortKey < b.sortKey ? -1 : (a.sortKey > b.sortKey ? 1 : 0);
    });
    for (i = 0; i < entries.length; i++) {
        files[i] = entries[i].file;
    }
    return files;
}

// 图片和文本共用编号规则，始终选择首个空闲名称。
function versionedFile(folder, stem, extension) {
    var file = new File(v28JoinPath(folder, stem + extension));
    for (var version = 2; file.exists; version++) {
        var suffix = version < 10 ? "0" + version : String(version);
        file = new File(v28JoinPath(folder, stem + "_v" + suffix + extension));
    }
    return file;
}

function v27PrepareOpenDocuments() {
    var previousDialogs = app.displayDialogs;
    var existingDocuments = [];
    var i;

    try {
        app.displayDialogs = DialogModes.ALL;

        for (i = 0; i < app.documents.length; i++) {
            existingDocuments.push(app.documents[i]);
        }

        // 先保存全部文档；任一保存失败时，不关闭其余文档。
        for (i = 0; i < existingDocuments.length; i++) {
            var documentToSave = existingDocuments[i];

            try {
                app.activeDocument = documentToSave;
                documentToSave.save();
            } catch (saveError) {
                alert(
                    "无法保存文档：\n" +
                    documentToSave.name +
                    "\n\n原因：" +
                    v27ErrorText(saveError) +
                    "\n\n批处理尚未开始。"
                );
                return false;
            }
        }

        // 全部保存成功后再关闭，避免保存阶段出现部分关闭。
        for (i = existingDocuments.length - 1; i >= 0; i--) {
            var documentToClose = existingDocuments[i];

            try {
                documentToClose.close(SaveOptions.DONOTSAVECHANGES);
            } catch (closeError) {
                alert(
                    "无法关闭文档：\n" +
                    documentToClose.name +
                    "\n\n原因：" +
                    v27ErrorText(closeError) +
                    "\n\n批处理尚未开始。"
                );
                return false;
            }
        }

        return true;
    } finally {
        app.displayDialogs = previousDialogs;
    }
}

function v27CheckWritableFolder(folder, diagnostic) {
    var probe;
    var probeName = "_even_v29_write_test_" + new Date().getTime();
    var suffix = 0;
    // 避开已有文件；清理时只处理本次检查创建的文件。
    do {
        probe = new File(v28JoinPath(folder, probeName + "_" + suffix + ".tmp"));
        suffix++;
    } while (probe.exists);

    var opened = false;
    var wrote = false;
    var closed = true;
    var removed = true;
    var errors = [];
    var stage = "创建测试文件";

    if (diagnostic) {
        diagnostic.errorText = "";
    }

    try {
        probe.encoding = "UTF-8";

        opened = probe.open("w");

        if (opened) {
            stage = "写入测试内容";
            wrote = probe.write("write-test") !== false;
            if (!wrote) {
                errors.push(stage + "失败：" + (probe.error || "未返回具体原因"));
            }
        } else {
            errors.push(stage + "失败：" + (probe.error || "未返回具体原因"));
        }
    } catch (e) {
        wrote = false;
        errors.push(stage + "失败：" + v27ErrorText(e));
    } finally {
        try {
            // ExtendScript File没有opened属性，必须使用open()的返回值。
            if (opened) {
                closed = probe.close() !== false;
                if (!closed) {
                    errors.push("关闭测试文件失败：" + (probe.error || "未返回具体原因"));
                }
            }
        } catch (closeError) {
            closed = false;
            errors.push("关闭测试文件失败：" + v27ErrorText(closeError));
        }

        try {
            if (opened && probe.exists) {
                removed = probe.remove() !== false && !probe.exists;
                if (!removed) {
                    errors.push("清理测试文件失败：" + (probe.error || "未返回具体原因") +
                        "\n测试文件：" + probe.fsName);
                }
            }
        } catch (removeError) {
            removed = false;
            errors.push("清理测试文件失败：" + v27ErrorText(removeError) +
                "\n测试文件：" + probe.fsName);
        }
    }

    if (diagnostic) {
        diagnostic.errorText = errors.join("\n");
    }
    return opened && wrote && closed && removed && !probe.exists;
}

function v27TryCloseDocument(doc, fileName, anomalies, unclosedDocs) {
    if (!doc) {
        return true;
    }

    try {
        doc.close(SaveOptions.DONOTSAVECHANGES);
        return true;
    } catch (firstError) {
        try {
            app.activeDocument = doc;
            doc.close(SaveOptions.DONOTSAVECHANGES);
            return true;
        } catch (secondError) {
            v27AddAnomaly(
                anomalies,
                "文档关闭失败",
                fileName,
                v27ErrorText(secondError)
            );

            if (unclosedDocs) {
                unclosedDocs.push({
                    doc: doc,
                    fileName: fileName
                });
            }

            return false;
        }
    }
}

function v27RetryUnclosedDocuments(unclosedDocs, anomalies) {
    for (var i = 0; i < unclosedDocs.length; i++) {
        try {
            unclosedDocs[i].doc.close(SaveOptions.DONOTSAVECHANGES);
        } catch (e) {
            v27AddAnomaly(
                anomalies,
                "文档最终关闭失败",
                unclosedDocs[i].fileName,
                v27ErrorText(e)
            );
        }
    }
}

function v27CleanupMemory(fileName, anomalies) {
    try {
        app.purge(PurgeTarget.ALLCACHES);
    } catch (e) {
        v27AddAnomaly(
            anomalies,
            "缓存清理失败",
            fileName,
            v27ErrorText(e)
        );
    }

    try {
        if ($.gc) {
            $.gc();
        }
    } catch (gcError) {
        v27AddAnomaly(
            anomalies,
            "脚本内存清理失败",
            fileName,
            v27ErrorText(gcError)
        );
    }
}

function v27NormalizeICC(icc) {
    if (!icc || icc == "未嵌入ICC") {
        return "未嵌入颜色配置文件";
    }

    return icc;
}

function v27SaveProductionFile(doc, outputFile, extension) {
    if (outputFile.exists) {
        throw new Error("目标文件已存在，未执行覆盖");
    }

    try {
        if (extension == ".jpg") {
            var jpgOptions = new JPEGSaveOptions();
            jpgOptions.quality = 12;
            jpgOptions.embedColorProfile = true;
            jpgOptions.formatOptions = FormatOptions.STANDARDBASELINE;

            doc.saveAs(
                outputFile,
                jpgOptions,
                true,
                Extension.LOWERCASE
            );
        } else {
            var tifOptions = new TiffSaveOptions();
            tifOptions.imageCompression = TIFFEncoding.TIFFLZW;
            tifOptions.embedColorProfile = true;
            // 不展平源文档；保存合成图并保留透明。
            tifOptions.layers = false;
            tifOptions.transparency = true;
            // 固定为Windows既有字节序，避免macOS使用不同默认值。
            tifOptions.byteOrder = ByteOrder.IBM;

            doc.saveAs(
                outputFile,
                tifOptions,
                true,
                Extension.LOWERCASE
            );
        }

        if (!outputFile.exists || outputFile.length <= 0) {
            throw new Error("Photoshop未生成有效目标文件");
        }
    } catch (saveError) {
        var partialCleanupError = "";

        try {
            if (outputFile.exists) {
                if (outputFile.remove() === false || outputFile.exists) {
                    partialCleanupError = "删除返回失败";
                }
            }
        } catch (removePartialError) {
            partialCleanupError = v27ErrorText(removePartialError);
        }

        if (partialCleanupError) {
            throw new Error(
                v27ErrorText(saveError) +
                "；同时无法删除半成品：" + outputFile.fsName +
                "（" + partialCleanupError + "）"
            );
        }

        throw saveError;
    }
}

function v27SafeWriteUTF8(file, text) {
    var opened = false;
    var existedBefore = file.exists;

    if (existedBefore) {
        throw new Error("目标文本文件已存在，未执行覆盖");
    }

    try {
        file.encoding = "UTF-8";
        opened = file.open("w");

        if (!opened) {
            throw new Error("无法打开文本文件进行写入");
        }

        if (!file.write("\uFEFF" + text)) {
            throw new Error("文本内容写入失败");
        }

        if (file.close() === false) {
            throw new Error("文本文件关闭失败");
        }

        opened = false;

        if (!file.exists || file.length <= 0) {
            throw new Error("未生成有效文本文件");
        }
    } catch (writeError) {
        var cleanupErrorText = "";

        try {
            if (opened) {
                if (file.close() === false) {
                    cleanupErrorText = "关闭失败";
                }
            }
        } catch (closeError) {
            cleanupErrorText = v27ErrorText(closeError);
        }

        opened = false;

        try {
            if (!existedBefore && file.exists) {
                if (file.remove() === false || file.exists) {
                    cleanupErrorText += (cleanupErrorText ? "；" : "") +
                        "删除失败";
                }
            }
        } catch (removeError) {
            cleanupErrorText += (cleanupErrorText ? "；" : "") +
                v27ErrorText(removeError);
        }

        if (cleanupErrorText) {
            throw new Error(
                v27ErrorText(writeError) +
                "；同时无法清理未完成文本：" + file.fsName +
                "（" + cleanupErrorText + "）"
            );
        }

        throw writeError;
    } finally {
        try {
            if (opened) {
                file.close();
            }
        } catch (finalCloseError) {
        }
    }
}

function v27NumberText(value) {
    var rounded = Math.round(value);
    return Math.abs(value - rounded) < 0.05 ? String(rounded) : value.toFixed(1);
}

function v27GroupRecords(records, keyFunction, labelFunction) {
    // 用字符串索引定位分组，数组保留首次出现的顺序。
    var groups = [];
    var byKey = {};
    for (var i = 0; i < records.length; i++) {
        var key = "$" + keyFunction(records[i]);
        if (byKey.hasOwnProperty(key)) {
            byKey[key].count++;
        } else {
            var group = { label: labelFunction(records[i]), count: 1 };
            byKey[key] = group;
            groups.push(group);
        }
    }
    return groups;
}

function v28HasSizeDifference(records) {
    if (records.length <= 1) {
        return false;
    }

    var base = records[0];

    for (var i = 1; i < records.length; i++) {
        if (
            Math.abs(records[i].width - base.width) > 0.300001 ||
            Math.abs(records[i].height - base.height) > 0.300001
        ) {
            return true;
        }
    }

    return false;
}

function v28HasDPIDifference(records) {
    if (records.length <= 1) {
        return false;
    }

    var base = records[0].dpi;

    for (var i = 1; i < records.length; i++) {
        if (Math.abs(records[i].dpi - base) > 1) {
            return true;
        }
    }

    return false;
}

function v27RegisterDifferenceAnomalies(records, anomalies) {
    // 沿用既有生产容差：尺寸差不超过0.3 cm不报警。
    if (v28HasSizeDifference(records)) {
        for (var i = 0; i < records.length; i++) {
            v27AddAnomaly(
                anomalies,
                "制作尺寸存在差异",
                records[i].fileName,
                records[i].width.toFixed(1) + " × " +
                records[i].height.toFixed(1) + " cm"
            );
        }
    }

    // 沿用既有生产容差：DPI差不超过1不报警。
    if (v28HasDPIDifference(records)) {
        for (var d = 0; d < records.length; d++) {
            v27AddAnomaly(
                anomalies,
                "制作分辨率存在差异",
                records[d].fileName,
                v27NumberText(records[d].dpi) + " DPI"
            );
        }
    }

    // 只需判断是否存在第二种色彩组合，沿用交付说明的分组键。
    if (records.length < 2) {
        return;
    }
    var firstColor = records[0].mode + "|" + records[0].icc;
    var k = 1;
    while (k < records.length && (records[k].mode + "|" + records[k].icc) == firstColor) {
        k++;
    }
    if (k < records.length) {
        for (var c = 0; c < records.length; c++) {
            v27AddAnomaly(
                anomalies,
                "色彩模式或ICC存在差异",
                records[c].fileName,
                records[c].mode + " / " + records[c].icc
            );
        }
    }
}

function v27FormatDuration(seconds) {
    var total = Math.max(0, Math.round(seconds));
    var hours = Math.floor(total / 3600);
    var minutes = Math.floor((total % 3600) / 60);
    var secs = total % 60;
    var parts = [];

    if (hours > 0) {
        parts.push(hours + "小时");
    }

    if (minutes > 0 || hours > 0) {
        parts.push(minutes + "分");
    }

    parts.push(secs + "秒");
    return parts.join("");
}

// 读取像素时隔离标尺单位，避免 UnitValue 使用默认换算基准。
function v32OutputSizeCM(doc) {
    var oldUnits = app.preferences.rulerUnits;
    try {
        app.preferences.rulerUnits = Units.PIXELS;
        // 先还原整数像素，再用 254/100 换算，避免半厘米边界的浮点误差。
        var scale = doc.resolution * 100;
        return {
            width: Math.round(doc.width.value) * 254 / scale,
            height: Math.round(doc.height.value) * 254 / scale
        };
    } finally {
        app.preferences.rulerUnits = oldUnits;
    }
}

function v32DeliverySize(record) {
    return Math.round(record.width) + " × " + Math.round(record.height) + " cm";
}

function v27BuildDeliveryText(projectName, endTimeText, records) {
    var text = "";
    text += "========================\n";
    text += projectName + " 交付说明\n";
    text += "========================\n\n";
    text += "完稿时间：\n" + endTimeText + "\n\n";
    text += "文件数量：\n" + records.length + " 个\n\n";

    var sizeGroups = v27GroupRecords(records, v32DeliverySize, v32DeliverySize);
    text += "制作尺寸：\n";
    for (var s = 0; s < sizeGroups.length; s++) {
        text += sizeGroups[s].label + "（" + sizeGroups[s].count + "个文件）\n";
    }
    text += "\n";

    var dpiGroups = v27GroupRecords(
        records,
        function(r) {
            return r.dpi.toFixed(1);
        },
        function(r) {
            return v27NumberText(r.dpi) + " DPI";
        }
    );

    text += "制作分辨率：\n";
    for (var d = 0; d < dpiGroups.length; d++) {
        text += dpiGroups[d].label + "（" + dpiGroups[d].count + "个文件）\n";
    }
    text += "\n";

    var colorGroups = v27GroupRecords(
        records,
        function(r) {
            return r.mode + "|" + r.icc;
        },
        function(r) {
            return r.mode + "\n" + r.icc;
        }
    );

    text += "色彩模式：\n";
    for (var c = 0; c < colorGroups.length; c++) {
        text += colorGroups[c].label + "（" + colorGroups[c].count + "个文件）\n";

        if (c < colorGroups.length - 1) {
            text += "\n";
        }
    }
    text += "\n\n";

    text += "交付文件列表：\n";
    for (var f = 0; f < records.length; f++) {
        text += records[f].fileName + "\n";
    }

    return text;
}

function v27BuildAnomalyText(anomalies) {
    if (anomalies.length === 0) {
        return "异常提醒：\n无\n\n";
    }

    var types = [];

    for (var i = 0; i < anomalies.length; i++) {
        var group = null;

        for (var t = 0; t < types.length; t++) {
            if (types[t].type == anomalies[i].type) {
                group = types[t];
                break;
            }
        }

        if (!group) {
            group = {
                type: anomalies[i].type,
                items: []
            };
            types.push(group);
        }

        group.items.push(anomalies[i]);
    }

    var text = "异常提醒：\n\n";

    for (var g = 0; g < types.length; g++) {
        text += types[g].type + "：" + types[g].items.length + "个文件\n";

        for (var n = 0; n < types[g].items.length; n++) {
            text += "  文件：" + types[g].items[n].fileName + "\n";
            text += "  原因：" + types[g].items[n].reason + "\n\n";
        }
    }

    return text;
}

function v27BuildRunLogText(
    projectName,
    scannedCount,
    successCount,
    runSecondsValue,
    anomalies,
    environment
) {
    var failedCount = scannedCount - successCount;
    var text = "";

    text += "========================\n";
    text += projectName + " 运行日志\n";
    text += "========================\n\n";
    text += "扫描文件数量：\n" + scannedCount + " 个\n\n";
    text += "成功输出数量：\n" + successCount + " 个\n\n";
    text += "失败文件数量：\n" + failedCount + " 个\n\n";
    text += "运行耗时：\n" + v27FormatDuration(runSecondsValue) + "\n\n";
    text += v28BuildEnvironmentText(environment);
    text += v27BuildAnomalyText(anomalies);
    text += "联系作者：\n";
    text += "huaping.woo@gmail.com\n\n\n";
    text += "                         by Huaping Woo\n";

    return text;
}

function v28VersionedTextFile(folder, baseName) {
    return versionedFile(folder, baseName, ".txt");
}

function v28FolderKey(folder) {
    try {
        return String(folder.absoluteURI).toLowerCase();
    } catch (absoluteURIError) {
        return String(folder).toLowerCase();
    }
}

function v28AddUniqueFolder(folders, folder) {
    if (!folder) {
        return;
    }

    var key = v28FolderKey(folder);

    for (var i = 0; i < folders.length; i++) {
        if (v28FolderKey(folders[i]) == key) {
            return;
        }
    }

    folders.push(folder);
}

function v28CurrentRunLogText(elapsedSeconds) {
    return v27BuildRunLogText(
        v27RuntimeState.projectName,
        v27RuntimeState.scannedCount,
        v27RuntimeState.successCount,
        elapsedSeconds,
        v27RuntimeState.anomalies,
        v27RuntimeState.environment
    );
}

function v28WriteRunLog(dateStamp, elapsedSeconds, fallbackFolder) {
    var folders = [];
    var baseName = dateStamp + "_" +
        v27SanitizeFilePart(v27RuntimeState.projectName) +
        "_运行日志";
    var lastError = "";
    var desktopFolderKey = "";

    try {
        var desktopFolder = Folder.desktop;
        v28AddUniqueFolder(folders, desktopFolder);
        desktopFolderKey = v28FolderKey(desktopFolder);
    } catch (desktopFolderError) {
        v27AddAnomaly(
            v27RuntimeState.anomalies,
            "桌面目录不可用",
            "运行日志",
            v27ErrorText(desktopFolderError)
        );
    }

    v28AddUniqueFolder(folders, fallbackFolder);

    try {
        v28AddUniqueFolder(folders, Folder.temp);
    } catch (tempFolderError) {
        v27AddAnomaly(
            v27RuntimeState.anomalies,
            "临时目录不可用",
            "运行日志",
            v27ErrorText(tempFolderError)
        );
    }

    for (var i = 0; i < folders.length; i++) {
        var runLogFile = null;

        try {
            runLogFile = v28VersionedTextFile(folders[i], baseName);
            v27SafeWriteUTF8(
                runLogFile,
                v28CurrentRunLogText(elapsedSeconds)
            );

            return {
                file: runLogFile,
                usedFallback: !desktopFolderKey ||
                    v28FolderKey(folders[i]) != desktopFolderKey,
                errorText: ""
            };
        } catch (writeError) {
            lastError = v27ErrorText(writeError);

            v27AddAnomaly(
                v27RuntimeState.anomalies,
                "运行日志写入失败",
                runLogFile ? runLogFile.fsName : "运行日志",
                lastError
            );
        }
    }

    return {
        file: null,
        usedFallback: false,
        errorText: lastError || "没有可写的日志目录"
    };
}

function v28WriteRunLogSafely(dateStamp, elapsedSeconds, fallbackFolder) {
    try {
        return v28WriteRunLog(dateStamp, elapsedSeconds, fallbackFolder);
    } catch (unexpectedLogError) {
        return {
            file: null,
            usedFallback: false,
            errorText: v27ErrorText(unexpectedLogError)
        };
    }
}

var v27RuntimeState = {
    projectName: "批处理",
    scannedCount: 0,
    successCount: 0,
    startMilliseconds: 0,
    anomalies: [],
    environment: null,
    outputFolder: null,
    batchStarted: false
};

function runV27() {
    var anomalies = [];
    var environment = v28InspectEnvironment();

    v27RuntimeState.projectName = "批处理";
    v27RuntimeState.scannedCount = 0;
    v27RuntimeState.successCount = 0;
    v27RuntimeState.startMilliseconds = 0;
    v27RuntimeState.anomalies = anomalies;
    v27RuntimeState.environment = environment;
    v27RuntimeState.outputFolder = null;
    v27RuntimeState.batchStarted = false;

    if (!v28ValidateEnvironment(environment)) {
        return;
    }

    var inputFolder = selectFolder("请选择需要处理的TIFF或JPG文件夹");

    if (!inputFolder) {
        return;
    }

    var outputParent = selectFolder("请选择输出位置");

    if (!outputParent) {
        return;
    }

    var projectName = v27ProjectName(inputFolder);
    v27RuntimeState.projectName = projectName;
    var dateStamp = v27DateStamp();
    var files = v27GetProductionFiles(inputFolder);
    v27RuntimeState.scannedCount = files.length;

    if (files.length === 0) {
        alert("没有找到TIFF或JPG文件");
        return;
    }

    var inputFolderName = v27SanitizeFilePart(
        v27DecodeName(inputFolder.name)
    );
    var outputFolder = new Folder(
        v28JoinPath(outputParent, inputFolderName + "_制作文件")
    );

    if (!outputFolder.exists && !outputFolder.create()) {
        alert("无法创建输出文件夹：\n" + outputFolder.fsName +
            "\n\n原因：" + (outputFolder.error || "系统未返回具体原因，请检查所选位置是否可用及文件夹创建权限。"));
        return;
    }

    var outputDiagnostic = {};
    if (!v27CheckWritableFolder(outputFolder, outputDiagnostic)) {
        alert("输出文件夹检查未通过：\n" + outputFolder.fsName +
            "\n\n原因：" + (outputDiagnostic.errorText || "无法完成文件写入检查") +
            "\n\n批处理尚未开始。请确认该位置可用后重新运行并选择输出位置。");
        return;
    }

    v27RuntimeState.outputFolder = outputFolder;

    if (!v27PrepareOpenDocuments()) {
        return;
    }

    v27RuntimeState.batchStarted = true;

    var startMilliseconds = new Date().getTime();
    v27RuntimeState.startMilliseconds = startMilliseconds;

    if (environment.warning) {
        v27AddAnomaly(
            anomalies,
            "环境兼容提醒",
            environment.productLabel,
            environment.warning
        );
    }

    var successRecords = [];
    var unclosedDocs = [];

    // 第一轮扫描：读取原稿属性和预警信息。
    for (var i = 0; i < files.length; i++) {
        var scanDoc = null;
        var scanFileName = decodeFileName(files[i]);
        var scanOldDialogs = app.displayDialogs;

        try {
            app.displayDialogs = DialogModes.NO;
            scanDoc = app.open(files[i]);

            var sourcePPI = scanDoc.resolution;
            var scanICC = v27NormalizeICC(getICCProfile(scanDoc));

            if (sourcePPI < 150) {
                v27AddAnomaly(
                    anomalies,
                    "低PPI",
                    scanFileName,
                    "原始PPI为" + v27NumberText(sourcePPI) + "，低于150"
                );
            }

            if (sourcePPI > 1500) {
                v27AddAnomaly(
                    anomalies,
                    "高PPI",
                    scanFileName,
                    "原始PPI为" + v27NumberText(sourcePPI) + "，高于1500"
                );
            }

            if (scanICC == "ICC读取失败") {
                v27AddAnomaly(
                    anomalies,
                    "ICC读取失败",
                    scanFileName,
                    "无法读取原稿ICC配置"
                );
            }
        } catch (scanError) {
            v27AddAnomaly(
                anomalies,
                scanDoc ? "文件检测失败" : "文件打开失败",
                scanFileName,
                v27ErrorText(scanError)
            );
        } finally {
            v27TryCloseDocument(scanDoc, scanFileName, anomalies, unclosedDocs);

            try {
                app.displayDialogs = scanOldDialogs;
            } catch (dialogError) {
                v27AddAnomaly(
                    anomalies,
                    "Photoshop状态恢复失败",
                    scanFileName,
                    v27ErrorText(dialogError)
                );
            }
        }

        if ((i + 1) % 20 === 0) {
            v27CleanupMemory(scanFileName, anomalies);
        }
    }

    v27CleanupMemory("第一轮扫描结束", anomalies);

    // 第二轮输出：保持像素，修改物理尺寸并按原稿格式保存。
    for (var j = 0; j < files.length; j++) {
        var doc = null;
        var outputFileName = decodeFileName(files[j]);
        var oldDialogs = app.displayDialogs;
        var stage = "准备处理";

        updateProgress(j + 1, files.length, outputFileName);

        try {
            app.displayDialogs = DialogModes.NO;
            stage = "打开文件";
            doc = app.open(files[j]);

            stage = "计算制作分辨率";
            var outputDPI = doc.resolution / 10;

            stage = "调整制作尺寸";
            doc.resizeImage(
                undefined,
                undefined,
                outputDPI,
                ResampleMethod.NONE
            );

            var sizeCM = v32OutputSizeCM(doc);
            var outputMode = getColorMode(doc);
            var outputICC = v27NormalizeICC(getICCProfile(doc));
            var extension = v27OutputExtension(files[j]);
            var outputFile = versionedFile(
                outputFolder,
                v27BaseName(outputFileName) + "_定稿",
                extension
            );

            stage = extension == ".jpg" ? "保存JPG" : "保存TIFF";
            v27SaveProductionFile(doc, outputFile, extension);

            successRecords.push({
                fileName: decodeFileName(outputFile),
                width: sizeCM.width,
                height: sizeCM.height,
                dpi: outputDPI,
                mode: outputMode,
                icc: outputICC
            });
            v27RuntimeState.successCount = successRecords.length;
        } catch (outputError) {
            v27AddAnomaly(
                anomalies,
                stage + "失败",
                outputFileName,
                v27ErrorText(outputError)
            );
        } finally {
            v27TryCloseDocument(doc, outputFileName, anomalies, unclosedDocs);

            try {
                app.displayDialogs = oldDialogs;
            } catch (restoreError) {
                v27AddAnomaly(
                    anomalies,
                    "Photoshop状态恢复失败",
                    outputFileName,
                    v27ErrorText(restoreError)
                );
            }
        }

        if ((j + 1) % 20 === 0) {
            v27CleanupMemory(outputFileName, anomalies);
        }
    }

    v27CleanupMemory("第二轮输出结束", anomalies);
    v27RetryUnclosedDocuments(unclosedDocs, anomalies);
    v27RegisterDifferenceAnomalies(successRecords, anomalies);

    var endTimeText = getChinaTime();
    var endMilliseconds = new Date().getTime();
    var elapsedSeconds = Math.round((endMilliseconds - startMilliseconds) / 1000);

    if (successRecords.length > 0) {
        var deliveryFile = v28VersionedTextFile(
            outputFolder,
            dateStamp + "_" + projectName + "_交付说明"
        );

        try {
            v27SafeWriteUTF8(
                deliveryFile,
                v27BuildDeliveryText(projectName, endTimeText, successRecords)
            );
        } catch (deliveryError) {
            v27AddAnomaly(
                anomalies,
                "交付说明写入失败",
                decodeFileName(deliveryFile),
                v27ErrorText(deliveryError)
            );
        }
    } else {
        v27AddAnomaly(
            anomalies,
            "未形成交付",
            projectName,
            "没有文件成功输出，因此未生成交付说明"
        );
    }

    var runLogResult = v28WriteRunLogSafely(
        dateStamp,
        elapsedSeconds,
        outputFolder
    );

    if (!runLogResult.file) {
        alert(
            "批处理已经结束，但运行日志写入失败。\n\n" +
            "原因：" + runLogResult.errorText
        );
    } else if (runLogResult.usedFallback) {
        alert(
            "桌面不可写，运行日志已保存到备用位置：\n" +
            runLogResult.file.fsName
        );
    }

    try {
        v28SetProgressText(
            "批处理完成：成功" + successRecords.length +
            "个，失败" + (files.length - successRecords.length) + "个"
        );
    } catch (statusError) {}
}

function v27RunSafely() {
    var originalDialogs = app.displayDialogs;

    try {
        runV27();
    } catch (fatalError) {
        var fatalReason = v27ErrorText(fatalError);

        v27AddAnomaly(
            v27RuntimeState.anomalies,
            "批处理意外终止",
            v27RuntimeState.projectName,
            fatalReason
        );

        if (v27RuntimeState.batchStarted) {
            try {
                app.displayDialogs = DialogModes.NO;

                while (app.documents.length > 0) {
                    app.activeDocument.close(SaveOptions.DONOTSAVECHANGES);
                }
            } catch (closeFatalError) {
                v27AddAnomaly(
                    v27RuntimeState.anomalies,
                    "批处理清理失败",
                    v27RuntimeState.projectName,
                    v27ErrorText(closeFatalError)
                );
            }
        }

        var emergencySeconds = v27RuntimeState.startMilliseconds > 0 ?
            Math.round(
                (new Date().getTime() - v27RuntimeState.startMilliseconds) / 1000
            ) :
            0;
        var emergencyLogResult = v28WriteRunLogSafely(
            v27DateStamp(),
            emergencySeconds,
            v27RuntimeState.outputFolder
        );

        if (emergencyLogResult.file) {
            alert(
                "批处理意外终止。\n\n" +
                "原因：" + fatalReason +
                "\n\n运行日志：" + emergencyLogResult.file.fsName
            );
        } else {
            alert(
                "批处理意外终止，并且无法写入运行日志。\n\n" +
                "原因：" + fatalReason +
                "\n日志错误：" + emergencyLogResult.errorText
            );
        }
    } finally {
        try {
            app.displayDialogs = originalDialogs;
        } catch (ignoreRestore) {}
    }
}

v27RunSafely();
