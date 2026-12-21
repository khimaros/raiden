# deterministic dark OLED CLI hero capture for raiden (based on brand-identity/references/vhs-theme.tape).
# run via `make media`; uses synthetic fixture disks (vda..vdd) from raiden.toml with zero real host data.

Set Shell "bash"
Set Width 1280
Set Height 800
Set FontSize 18
Set Padding 28
Set WindowBar Colorful
Set BorderRadius 14
Set Margin 0
Set Framerate 30
Set TypingSpeed 0ms
Set Theme { "name": "khimaros-oled", "black": "#09090b", "red": "#f87171", "green": "#4ade80", "yellow": "#fbbf24", "blue": "#60a5fa", "magenta": "#c084fc", "cyan": "#22d3ee", "white": "#ececee", "brightBlack": "#52525b", "brightRed": "#fca5a5", "brightGreen": "#86efac", "brightYellow": "#fde68a", "brightBlue": "#93c5fd", "brightMagenta": "#d8b4fe", "brightCyan": "#67e8f9", "brightWhite": "#ffffff", "background": "#09090b", "foreground": "#ececee", "selection": "#232329", "cursor": "#ececee" }

Hide
Type 'export PATH="$PWD/target/release:$PATH" PS1="\[\e[1;31m\]$\[\e[0m\] "'
Enter
Type "clear"
Enter
Sleep 200ms
Show

Type "raiden config validate"
Enter
Sleep 200ms

Type "raiden devices"
Enter
Sleep 200ms

Type "raiden run map --dry-run"
Enter
Sleep 200ms

Type "raiden status --dry-run"
Enter
Sleep 300ms

Screenshot docs/media/hero.png
