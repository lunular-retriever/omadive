-- BEGIN OMARCHY DIVE
-- Dedicated assistant shortcuts and floating rules.
o.bind("SUPER + CTRL + SHIFT + D", "Toggle Omarchy Dive", "omarchy-dive toggle")
o.bind("SUPER + CTRL + Escape", "Stop Omarchy Dive", "omarchy-dive cancel")
o.window({ class = "omarchy-dive", title = "Omarchy Dive" }, { float = true, size = { 540, 370 }, move = { "(monitor_w-window_w-36)", "(monitor_h-window_h-42)" } })
o.window({ class = "omarchy-dive", title = "Omarchy Dive Highlight" }, { float = true, no_initial_focus = true, no_dim = true, no_blur = true, no_shadow = true, border_size = 0, size = { "(monitor_w)", "(monitor_h)" }, move = { 0, 0 } })
-- END OMARCHY DIVE
