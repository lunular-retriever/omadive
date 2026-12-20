-- BEGIN OMARCHY DIVE
-- Dedicated assistant shortcuts and floating rules.
o.bind("SUPER + CTRL + SHIFT + D", "Toggle Omarchy Dive", "omarchy-dive toggle")
o.bind("SUPER + CTRL + Escape", "Stop Omarchy Dive", "omarchy-dive cancel")
o.bind_hold("SUPER + CTRL + ALT + SPACE", "Omarchy Dive hold to talk", "omarchy-dive ptt-start", "Omarchy Dive release to transcribe", "omarchy-dive ptt-stop")
o.window({ class = "omarchy-dive", title = "Omarchy Dive" }, { float = true, size = { 480, 330 }, move = { "(monitor_w-window_w-36)", "(monitor_h-window_h-42)" } })
o.window({ class = "omarchy-dive", title = "Omarchy Dive Compact" }, { float = true, pin = true, no_initial_focus = true, no_dim = true, no_blur = true, border_size = 0, size = { 420, 90 }, move = { "(monitor_w-window_w-36)", "(monitor_h-window_h-42)" } })
-- END OMARCHY DIVE
