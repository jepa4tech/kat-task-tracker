$ErrorActionPreference = "SilentlyContinue"
Add-Type -AssemblyName System.Speech
$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine

function Add-WakeGrammar([string]$phrase, [bool]$withDictation) {
    $gb = New-Object System.Speech.Recognition.GrammarBuilder
    $gb.Culture = $rec.RecognizerInfo.Culture
    $gb.Append($phrase)
    if ($withDictation) { $gb.AppendDictation() }
    $g = New-Object System.Speech.Recognition.Grammar($gb)
    $rec.LoadGrammar($g)
}

# Two pronunciations Windows commonly returns for "Intoy".
Add-WakeGrammar "hey intoy" $false
Add-WakeGrammar "hey in toy" $false
Add-WakeGrammar "hey intoy" $true
Add-WakeGrammar "hey in toy" $true

$rec.SetInputToDefaultAudioDevice()
# Give the Windows speech engine a brief warm-up before KAT advertises wake readiness.
Start-Sleep -Milliseconds 300
[Console]::WriteLine("READY|hey intoy")
[Console]::Out.Flush()

while ($true) {
    try {
        $r = $rec.Recognize()
        if ($null -ne $r -and $r.Confidence -ge 0.34) {
            [Console]::WriteLine("WAKE|" + $r.Text.Trim() + "|" + $r.Confidence.ToString("0.000"))
            [Console]::Out.Flush()
            try { $rec.RecognizeAsyncCancel() } catch {}
            try { $rec.SetInputToNull() } catch {}
            try { $rec.Dispose() } catch {}
            exit 0
        }
    } catch {
        Start-Sleep -Milliseconds 150
    }
}
