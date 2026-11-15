#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ORION_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "Building ORION M4 Native Desktop Application..."
mkdir -p "$ORION_ROOT/bin" "$ORION_ROOT/dist/Orion.app/Contents/MacOS" "$ORION_ROOT/dist/Orion.app/Contents/Resources"

# 1. Compile Swift Native App
swiftc -O -framework Cocoa -framework WebKit "$ORION_ROOT/src/orion_macos_app.swift" -o "$ORION_ROOT/bin/orion-desktop"
cp "$ORION_ROOT/bin/orion-desktop" "$ORION_ROOT/dist/Orion.app/Contents/MacOS/Orion"

# 2. Generate Info.plist
cat << 'EOF' > "$ORION_ROOT/dist/Orion.app/Contents/Info.plist"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>Orion</string>
    <key>CFBundleIdentifier</key>
    <string>com.orion.operator.desktop</string>
    <key>CFBundleName</key>
    <string>Orion</string>
    <key>CFBundleDisplayName</key>
    <string>ORION Command</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>4.0.0</string>
    <key>CFBundleVersion</key>
    <string>4.0.0</string>
    <key>LSMinimumSystemVersion</key>
    <string>14.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSAppTransportSecurity</key>
    <dict>
        <key>NSAllowsLocalnetworking</key>
        <true/>
        <key>NSAllowsArbitraryLoads</key>
        <true/>
    </dict>
</dict>
</plist>
EOF

chmod +x "$ORION_ROOT/bin/orion-desktop" "$ORION_ROOT/dist/Orion.app/Contents/MacOS/Orion"
echo "Orion.app successfully packaged in: $ORION_ROOT/dist/Orion.app"
