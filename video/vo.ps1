Add-Type -AssemblyName System.Speech
$data = Get-Content -Raw -Encoding UTF8 vo.json | ConvertFrom-Json
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice("Microsoft Heera")
$s.Rate = 2
foreach ($set in 'demo','launch') {
  $i = 0
  foreach ($line in $data.$set) {
    $path = Join-Path (Get-Location) ("public\vo\{0}-{1:d2}.wav" -f $set, $i)
    $s.SetOutputToWaveFile($path); $s.Speak($line); $s.SetOutputToNull()
    $i++
  }
}
$s.Dispose()
