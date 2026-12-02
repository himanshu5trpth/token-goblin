# Use the environment created for this checkout, regardless of global Conda registration.
$goblinPython = Join-Path $PSScriptRoot '.conda/apicc/python.exe'
if (-not (Test-Path -LiteralPath $goblinPython)) {
    throw 'Create the apicc environment as described in README.md.'
}
& $goblinPython -m token_goblin @args
exit $LASTEXITCODE
