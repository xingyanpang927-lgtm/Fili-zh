#target indesign

// ============================================================
//  Template Scanner
//   Reads the user's template (config.json → template.path, else the active
//   document) and counts the Img_## image frames on each page, producing a
//   capacity map { page : imageCount }. Writes it to
//   04_Blueprint/template_scan.json for the control panel to read back.
//
//   Frame-naming contract (the template author must follow this):
//     - image slots : Img_01, Img_02, … Img_NN  (rectangles)
//     - titles      : PageTitle, PageTitle#3, PageTitle#4
//     - other text  : ProjectName, Citation
// ============================================================

function main() {
    var scriptFile  = new File($.fileName);
    var projectRoot = scriptFile.parent.parent.parent.fsName;  // V5/ → 02_Script/ → root

    // ── Resolve template path from config.json (optional) ──────────────
    var tpath = "";
    var cfgFile = new File(projectRoot + "/config.json");
    if (cfgFile.exists) {
        cfgFile.open('r');
        var raw = cfgFile.read();
        cfgFile.close();
        try {
            var cfg = eval("(" + raw + ")");
            if (cfg.template && cfg.template.path) tpath = cfg.template.path;
        } catch (e) {}
    }

    // ── Resolve the document to scan ───────────────────────────────────
    var doc = null;
    if (tpath && tpath.length) {
        var tf = new File(tpath);
        if (tf.exists) {
            for (var d = 0; d < app.documents.length; d++) {
                try { if (app.documents[d].fullName.fsName === tf.fsName) { doc = app.documents[d]; break; } } catch (e) {}
            }
            if (!doc) { try { doc = app.open(tf); } catch (e) { alert("🚨 无法打开模板:\n" + tpath + "\n" + e); return; } }
        }
    }
    if (!doc) {
        if (app.documents.length === 0) {
            alert("🚨 请先打开你的模板文件，或在控制面板设置模板路径！");
            return;
        }
        doc = app.activeDocument;
    }

    // ── Count Img_## rectangles per page ───────────────────────────────
    var map = {};
    var pagesWithImages = 0;
    for (var i = 0; i < doc.pages.length; i++) {
        var pg    = doc.pages[i];
        var rects = pg.rectangles;
        var n = 0;
        for (var r = 0; r < rects.length; r++) {
            if (String(rects[r].name).indexOf("Img_") === 0) n++;
        }
        if (n > 0) { map[(i + 1)] = n; pagesWithImages++; }
    }

    // ── Serialize and write the sidecar ────────────────────────────────
    var parts = [];
    for (var k in map) { parts.push('"' + k + '": ' + map[k]); }
    var jsonStr = "{" + parts.join(", ") + "}";

    var blueprintDir = new Folder(projectRoot + "/04_Blueprint");
    if (!blueprintDir.exists) blueprintDir.create();
    var out = new File(projectRoot + "/04_Blueprint/template_scan.json");
    out.encoding = "UTF-8";
    out.open('w');
    out.write(jsonStr);
    out.close();

    alert("✅ 模板扫描完成！\n文档: " + doc.name +
          "\n含图片框的页面: " + pagesWithImages +
          "\n\n请回到控制面板查看容量映射（已自动填入）。");
}

main();
