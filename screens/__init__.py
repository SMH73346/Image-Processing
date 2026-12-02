"""The app's screens, one module per tab. Each has:

- its handlers (plain functions, testable without a browser),
- layout(ui): creates its components inside the current gr.Tab and stores them on `ui`,
- wire(ui): connects its events; it may use other screens' components from `ui`.

app.py builds the tabs in order, calls every layout(), then every wire()."""
