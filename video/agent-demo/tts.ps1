Add-Type -AssemblyName System.Speech
$steps = Get-Content -Raw -Encoding UTF8 steps.json | ConvertFrom-Json
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice("Microsoft Heera"); $s.Rate = 2
New-Item -ItemType Directory -Force vo | Out-Null
foreach ($step in $steps) { $s.SetOutputToWaveFile((Join-Path (Get-Location) "vo\$($step.id).wav")); $s.Speak($step.say); $s.SetOutputToNull() }
$s.Dispose()
