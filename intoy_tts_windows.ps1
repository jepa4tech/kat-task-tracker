param(
    [Parameter(Mandatory=$true)]
    [string]$Text
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    # Slightly quicker than the Windows default while remaining natural.
    $speaker.Rate = 1
    $speaker.Speak($Text)
}
finally {
    $speaker.Dispose()
}
