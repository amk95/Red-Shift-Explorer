# Redshift Explorer

Drag a star or a galaxy around Earth and watch what happens to its light, and why.
Runs offline on Windows 10 and 11.

## Set up and run

You need 64-bit Python 3.11 or newer from
[python.org](https://www.python.org/downloads/windows/).
Open PowerShell or Command Prompt in this folder:

```
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

Only the install step needs the internet. After that, the last line starts the program.

## Run the tests

```
.venv\Scripts\python -m unittest -v
```

`tests/test_physics.py` holds the seven reference values. The other two files check the
velocity rules, the presets and the window itself, using a simulated mouse.

## Make a single .exe

```
.venv\Scripts\python -m pip install pyinstaller
.venv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --icon icon.ico --name RedshiftExplorer main.py
```

The result is `dist\RedshiftExplorer.exe`, roughly 85 to 110 MB. It needs no Python and no
other files. It takes a few seconds to start, because it unpacks itself each time. It is not
signed, so Windows SmartScreen may warn you the first time you run it.

## Using it

- Drag the glowing object to change its distance and direction. Its velocity stays the same.
- Drag the arrow tip to change its velocity. Drag the tip onto the object to stop it.
- Every slider has a number box. Speeds take km/s (`-300`) or a fraction of light speed (`0.1c`).
- F3 shows the frame rate. F11 is full screen.

## Choices worth knowing

**Galaxy mode starts at 0.5 Mpc, not 1 Mpc.** The Andromeda-like preset sits at 0.78 Mpc and
would not fit otherwise.

**The Andromeda-like preset shows z = -0.000825, not -0.001.** Its motion alone gives -0.001,
and the model then adds the expansion for 0.78 Mpc. The real Andromeda is bound to us by
gravity, so space does not expand between us and it.

**Distances in Galaxy mode are comoving**, as in the formula. Star mode uses a logarithmic
distance scale too.

**The arrow and the speed sliders are compressed.** On a true scale 300 km/s would be
invisible next to 0.9c. The arrow's direction is always exact.

**Sideways speed has a sign** that says which way round the object moves. It does not change
the redshift.

**If v_r and v_t together would pass 0.9c**, the one you are editing wins and the other shrinks.

**The bars show ln(1+z), not z.** The two effects multiply, so on this scale the Doppler and
expansion bars add up exactly to the total, and the longer bar really is the winner.

**The wave tells the same story in space.** Motion sets its length as it leaves the object, and
expansion stretches it further along the way. It is drawn to scale up to 4 times the rest
wavelength, and grows more slowly beyond that so it still fits on screen.

**"Exaggerate visuals" changes the wave and the object's colour only.** The spectrum is a
measurement, so it always shows true positions.

**Presets and Reset restore H0 = 67.4 and Ωm = 0.315.** "Balanced" only balances with those.

**A high H0 or Ωm can put a galaxy beyond the horizon**, where its light has not had time to
reach us. The program then says OUT OF SIGHT instead of inventing a redshift.

## Files

| File | What it does |
|---|---|
| `main.py` | Starts the program |
| `redshift_explorer/physics.py` | All redshift physics; NumPy and SciPy only |
| `redshift_explorer/state.py` | Position, velocity, presets and the rules that link them |
| `redshift_explorer/scales.py` | Screen scales and the visual exaggeration |
| `redshift_explorer/color.py` | Blackbody and spectrum colours |
| `redshift_explorer/wording.py` | Number formats and the one-sentence explanation |
| `redshift_explorer/space_view.py` | The map, with dragging and light waves |
| `redshift_explorer/spectrum_panel.py` | The two spectra |
| `redshift_explorer/readout.py` | Headline, bars and values |
| `redshift_explorer/controls.py` | Buttons, sliders and number boxes |
| `redshift_explorer/main_window.py` | Layout and the frame timer |
| `redshift_explorer/theme.py` | Colours, fonts and style |
| `icon.ico` | Icon for the .exe |
