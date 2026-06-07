#target indesign

// ============================================================
//  Auto Renderer  V5.3
//   - Populates "ProjectName" frame on every content page
//   - Robust PageTitle lookup (tries exact name then any match)
//   - Delta mode: appends pages to active document when data.mode === "delta"
//   - TOC removed — contents page is now created manually in InDesign
// ============================================================

// Resolve which document to use as the template. A user-designated template
// path (control panel → Template section, carried in the blueprint) takes
// precedence: reuse it if already open, otherwise open it. Falls back to the
// active document when no path is set.
function resolveTemplateDoc(data) {
    if (data.template_path && String(data.template_path).length) {
        var tf = new File(data.template_path);
        if (tf.exists) {
            for (var d = 0; d < app.documents.length; d++) {
                try { if (app.documents[d].fullName.fsName === tf.fsName) return app.documents[d]; } catch(e) {}
            }
            try { return app.open(tf); }
            catch(e) { alert("🚨 无法打开模板:\n" + data.template_path + "\n" + e); return null; }
        } else {
            alert("⚠️ 模板路径不存在，改用当前活动文档:\n" + data.template_path);
        }
    }
    if (app.documents.length === 0) {
        alert("🚨 请先打开你的模板文件，或在控制面板设置模板路径！");
        return null;
    }
    return app.activeDocument;
}

function main() {
    // ── 1. Resolve blueprint path via latest.txt ──────────────────────
    var scriptFile  = new File($.fileName);
    var projectRoot = scriptFile.parent.parent.parent.fsName;  // V5/ → 02_Script/ → root
    var latestPtr   = new File(projectRoot + "/04_Blueprint/latest.txt");

    var jsonFile;
    if (latestPtr.exists) {
        latestPtr.open('r');
        var bpPath = latestPtr.read().replace(/[\n\r]/g, '');
        latestPtr.close();
        jsonFile = new File(bpPath);
        if (!jsonFile.exists) {
            alert("🚨 latest.txt 指向的蓝图不存在:\n" + bpPath);
            return;
        }
        $.writeln("🤖 全自动模式 → " + jsonFile.name);
    } else {
        jsonFile = File.openDialog("请选择排版蓝图 (JSON)", "*.json", false);
        if (!jsonFile) return;
        $.writeln("📄 手动模式 → " + jsonFile.name);
    }

    jsonFile.open('r');
    var jsonString = jsonFile.read();
    jsonFile.close();

    var data;
    try { data = eval("(" + jsonString + ")"); }
    catch(e) { alert("🚨 JSON 解析失败:\n" + e); return; }

    var pagesData = data.pages_to_generate;
    if (!pagesData || pagesData.length === 0) {
        alert("🚨 蓝图中没有排版数据: " + jsonFile.name);
        return;
    }

    // ── Resolve the template document (designated path, else active doc) ─
    var doc = resolveTemplateDoc(data);
    if (!doc) return;

    // Delta mode — append new pages to the already-open completed book
    var isDelta = (data.mode === "delta");
    if (isDelta) {
        $.writeln("🔄 Delta Mode — appending " + pagesData.length + " new page(s) to active document");
        if (!confirm("Delta mode: " + pagesData.length + " new page(s) will be appended.\n\n" +
                     "Make sure the COMPLETED book is the active document in InDesign.\n\n" +
                     "Continue?")) {
            return;
        }
    }

    var generatedCount = 0;

    // ── 2. Render loop ─────────────────────────────────────────────────
    for (var i = 0; i < pagesData.length; i++) {
        var bp = pagesData[i];

        // Legacy guard — old blueprints may have TOC entries; skip them
        if (bp.page_type === "toc") continue;

        // ── Content page ───────────────────────────────────────────
        var rawIndex      = bp.source_template_index;
        var cleanIndex    = (rawIndex instanceof Array) ? rawIndex[0] : rawIndex;
        var templateIndex = parseInt(cleanIndex) - 1;

        if (templateIndex < 0 || templateIndex >= doc.pages.length) {
            $.writeln("⚠️ 跳过: 模板页 " + cleanIndex + " 超出范围");
            continue;
        }

        var sourcePage = doc.pages[templateIndex];
        var lastPage   = doc.pages.item(doc.pages.length - 1);
        var newPage    = sourcePage.duplicate(LocationOptions.AFTER, lastPage);
        generatedCount++;

        // Neutralize template image-frame fills. These frames carry a black
        // placeholder fill, so any empty leftover frame — or the margins left by a
        // fit placement — would otherwise paint the page black. Use allPageItems
        // (NOT .rectangles, which was only catching Img_01 and leaving Img_02..N
        // black) so every Img_ frame is reached, including any nested in groups.
        var _items = newPage.allPageItems;
        for (var _r = 0; _r < _items.length; _r++) {
            var _nm = "";
            try { _nm = String(_items[_r].name); } catch(e) {}
            if (_nm.indexOf("Img_") === 0) {
                try { _items[_r].fillColor = "None"; } catch(e) {}
            }
        }

        // PageTitle — big-four category. Exact match preferred; the loose
        // fallback must NOT grab the #3/#4 frames, so skip any name with "#".
        var titleFrame = newPage.textFrames.itemByName("PageTitle");
        if (!titleFrame.isValid) {
            var frames = newPage.textFrames;
            for (var f = 0; f < frames.length; f++) {
                var nm = String(frames[f].name);
                if (nm.indexOf("PageTitle") === 0 && nm.indexOf("#") === -1) {
                    titleFrame = frames[f];
                    break;
                }
            }
        }
        if (titleFrame.isValid) {
            try { titleFrame.contents = bp.page_title || ""; } catch(e) {}
        }

        // PageTitle#3 — material / thematic subfolder name (may be empty)
        var matFrame = newPage.textFrames.itemByName("PageTitle#3");
        if (matFrame.isValid) {
            try { matFrame.contents = bp.page_material || ""; } catch(e) {}
        }

        // PageTitle#4 — reserved for the user; the renderer never writes to it.

        // ProjectName — top-right corner badge
        var projFrame = newPage.textFrames.itemByName("ProjectName");
        if (projFrame.isValid) {
            try { projFrame.contents = bp.project_name || ""; } catch(e) {}
        }

        // Images + text elements
        for (var elementKey in bp.elements) {
            var elementValue = bp.elements[elementKey];

            if (elementKey.indexOf("Img_") === 0) {
                var stripped     = (elementValue.indexOf("../") === 0) ? elementValue.substring(3) : elementValue;
                var absolutePath = projectRoot + "/" + stripped;
                var imgFile      = new File(absolutePath);

                var imgFrame = newPage.rectangles.itemByName(elementKey);
                if (!imgFrame.isValid) {
                    var pb     = newPage.bounds;
                    var margin = 15;
                    imgFrame   = newPage.rectangles.add();
                    imgFrame.geometricBounds = [pb[0]+margin, pb[1]+margin, pb[2]-margin-30, pb[3]-margin];
                    imgFrame.name = elementKey;
                    imgFrame.strokeWeight = 0;
                }

                if (imgFrame.isValid && imgFile.exists) {
                    try {
                        imgFrame.place(imgFile);
                        if (imgFrame.images.length > 0) {
                            // Smart fit: FILL the frame (cover, touch all four corners)
                            // ONLY when the resulting crop is mild. When the image and
                            // frame aspect ratios differ strongly, FILL would zoom the
                            // image so far that you'd only see a tiny unreadable slice
                            // (the "way too large" pages) — in that case fall back to
                            // PROPORTIONALLY (show the whole image, accept some margin).
                            // Orientation relies on baked-upright pixels; never touch
                            // rotationAngle.
                            var ib = imgFrame.images[0].geometricBounds;  // native (placed at 100%)
                            var iw = ib[3] - ib[1], ih = ib[2] - ib[0];
                            var fb = imgFrame.geometricBounds;
                            var fw = fb[3] - fb[1], fh = fb[2] - fb[0];
                            var keep = 1;   // fraction of the image still visible if we FILL
                            if (iw > 0 && ih > 0 && fw > 0 && fh > 0) {
                                var fitS  = Math.min(fw / iw, fh / ih);
                                var fillS = Math.max(fw / iw, fh / ih);
                                if (fillS > 0) keep = fitS / fillS;
                            }
                            // keep >= 0.5  → FILL crops away ≤ half the image (acceptable)
                            // keep <  0.5  → FILL would hide most of it → show it whole
                            if (keep >= 0.5) {
                                imgFrame.fit(FitOptions.FILL_PROPORTIONALLY);
                            } else {
                                imgFrame.fit(FitOptions.PROPORTIONALLY);
                            }
                            imgFrame.fit(FitOptions.CENTER_CONTENT);
                        }
                    } catch(e) {
                        $.writeln("⚠️ 图片放置跳过: " + imgFile.name + " — " + e);
                    }
                }

            } else {
                var textFrame = newPage.textFrames.itemByName(elementKey);
                if (textFrame.isValid) {
                    try { textFrame.contents = String(elementValue).replace(/\n/g, '\r'); } catch(e) {}
                    if (elementKey === "Citation") {
                        // 5pt italic captions only. Style BEFORE size: switching to
                        // the Italic variant resets the run to the style group's
                        // default size, so size must be set last to stick.
                        try { textFrame.characters.everyItem().fontStyle = "Italic"; } catch(e) {}
                        try { textFrame.characters.everyItem().pointSize = 5; } catch(e) {}
                    }
                    // Other named text frames (Text_01/02/03 = extracted note
                    // sentences) keep the template's own paragraph style.
                }
            }
        }
    }

    if (isDelta) {
        alert("✨ Delta render complete — " + generatedCount + " new page(s) appended to the book.");
    } else {
        alert("✨ 渲染完成！共生成 " + generatedCount + " 页。");
    }
}

main();
