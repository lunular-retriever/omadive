-- BEGIN OMARCHY DIVE
-- Dedicated assistant shortcuts and floating rules.
o.bind("SUPER + CTRL + SHIFT + D", "Toggle omadive", "omadive toggle")
o.bind("SUPER + CTRL + Escape", "Stop omadive", "omadive cancel")
o.bind_hold("SUPER + CTRL + ALT + V", "omadive hold to talk", "omadive ptt-start", "omadive release to transcribe", "omadive ptt-stop")
o.window({ class = "omarchy-dive", title = "^(omadive|Omarchy Dive)$" }, { float = true, size = { 600, 480 }, move = { "(monitor_w-window_w-36)", "(monitor_h-window_h-42)" } })
o.window({ class = "omarchy-dive", title = "^(omadive|Omarchy Dive) Compact$" }, { float = true, pin = true, no_initial_focus = true, no_dim = true, no_blur = true, border_size = 0, move = { "(monitor_w-window_w-36)", "(monitor_h-window_h-42)" } })
-- END OMARCHY DIVE
