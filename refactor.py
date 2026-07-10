import os
import re

dashboard_path = 'dashboard.html'
with open(dashboard_path, 'r', encoding='utf-8') as f:
    html = f.read()

# Extract and remove style
style_match = re.search(r'<style>(.*?)</style>', html, re.DOTALL)
if style_match:
    style_content = style_match.group(1).strip()
    os.makedirs('assets', exist_ok=True)
    with open('assets/style.css', 'w', encoding='utf-8') as f:
        f.write(style_content)
    html = html[:style_match.start()] + '<link rel="stylesheet" href="/assets/style.css">\n' + html[style_match.end():]

# Extract and remove script
script_match = re.search(r'<script>(.*?)</script>', html, re.DOTALL)
if script_match:
    script_content = script_match.group(1).strip()
    with open('assets/app.js', 'w', encoding='utf-8') as f:
        f.write(script_content)
    html = html[:script_match.start()] + '<script src="/assets/app.js"></script>\n' + html[script_match.end():]

with open('dashboard.html', 'w', encoding='utf-8') as f:
    f.write(html)
print("Extracted CSS and JS.")

# Patch main.py
main_path = 'main.py'
with open(main_path, 'r', encoding='utf-8') as f:
    main_code = f.read()

static_handler = """        # Serve static assets
        if parsed_path.path.startswith('/assets/'):
            asset_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), parsed_path.path.lstrip('/'))
            try:
                with open(asset_path, 'rb') as f:
                    content = f.read()
                self.send_response(200)
                if asset_path.endswith('.css'):
                    self.send_header('Content-type', 'text/css')
                elif asset_path.endswith('.js'):
                    self.send_header('Content-type', 'application/javascript')
                self.end_headers()
                self.wfile.write(content)
            except FileNotFoundError:
                self.send_response(404)
                self.end_headers()
            return

        # Serve file HTML tại root"""

main_code = main_code.replace("        # Serve file HTML tại root", static_handler)

with open(main_path, 'w', encoding='utf-8') as f:
    f.write(main_code)
print("Patched main.py")
