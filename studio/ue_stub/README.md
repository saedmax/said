Put the engine's generated Python API stub here as `unreal.py` to turn on the
name check in `studio/tests/test_ue_scripts.py`.

On the PC it is created by the editor when Python developer mode is on
(Editor Preferences → Plugins → Python → Developer Mode), at
`<Project>/Intermediate/PythonStub/unreal.py`. It is large (tens of MB), so
it is ignored by git; copy it in locally or in CI when needed.
