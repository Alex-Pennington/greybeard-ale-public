#pragma once
/**
 * @file html_content.h
 * @brief Combined HTML/CSS/JS for M110A Test GUI
 * 
 * This file combines modular components:
 * - html_common.h      - Shared CSS and utilities
 * - html_tab_melpe.h   - MELPe Vocoder tab
 * - html_tab_codec2.h  - Codec2 Vocoder tab (open source)
 */

#include "html_common.h"
#include "html_tab_melpe.h"
#include "html_tab_codec2.h"

#include <string>
#include <sstream>

namespace test_gui {

// Build the complete HTML page from modular components
inline std::string build_html_page() {
    std::ostringstream html;
    
    html << R"HTML(<!DOCTYPE html>
<html>
<head>
    <title>M110A Vocoder Suite</title>
    <style>
)HTML";

    // Include CSS from modules
    html << HTML_CSS;           // Common styles
    html << HTML_CSS_MELPE;     // MELPe styles
    html << HTML_CSS_CODEC2;    // Codec2 styles

    html << R"HTML(
    </style>
</head>
<body>
    <div class="container">
        <h1>M110A Vocoder Suite</h1>
        
        <div class="tabs">
            <button class="tab active" onclick="showTab('melpe')">MELPe Vocoder</button>
            <button class="tab" onclick="showTab('codec2')">Codec2 Vocoder</button>
        </div>
)HTML";

    // Include tab content from modules
    html << HTML_TAB_MELPE;
    html << HTML_TAB_CODEC2;

    html << R"HTML(
    </div>
    
    <script>
)HTML";

    // Include JavaScript from modules
    html << HTML_JS_COMMON;
    html << HTML_JS_MELPE;
    html << HTML_JS_CODEC2;

    // Tab navigation and initialization
    html << R"JS(
        // Tab navigation
        function showTab(name) {
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
            document.querySelector('.tab[onclick*="' + name + '"]').classList.add('active');
            document.getElementById('tab-' + name).classList.add('active');
            if (name === 'melpe') loadMelpeFiles();
            if (name === 'codec2') loadCodec2Files();
        }
        
        // Initialize on load
        document.addEventListener('DOMContentLoaded', function() {
            loadMelpeFiles();
            loadCodec2Files();
            updateCodec2RateBadge();
        });
)JS";

    html << R"HTML(
    </script>
</body>
</html>
)HTML";

    return html.str();
}

// For backward compatibility, provide static HTML_PAGE
// Note: This is now dynamically generated
inline const char* get_html_page() {
    static std::string html_cache;
    if (html_cache.empty()) {
        html_cache = build_html_page();
    }
    return html_cache.c_str();
}

// Macro for easy access in server.h
#define HTML_PAGE test_gui::get_html_page()

} // namespace test_gui
