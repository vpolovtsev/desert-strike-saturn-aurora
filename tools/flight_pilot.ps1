# Only input goes to the game. The debugger snapshot is read-only telemetry;
# it is never loaded, patched, or copied back into the emulator's state dir.
function Invoke-Flight([string]$id) {
    if ($id -match '^(union|court|choir)-film$') {
        # No controller input in transit. Save exactly one state and image
        # per shot. Read scene and animation tick from this disc's own COFF.
        $prefix=$Matches[1]
        $shots=@(
            @(14,98,'orbit'),@(7,8,'launch'),@(7,107,'pass'),
            @(3,14,'bridge'),@(4,14,'phase'),@(5,57,'touch'),@(6,0,'dispatch')
        )
        $index=0
        for ($probe=0; $probe -lt 64; $probe++) {
            Save-State 'film-position'
            $state=Join-Path $run 'film-position.mc0'
            $reading=& python (Join-Path $Project 'tools/planetfall_gate.py') $Cue $state --travel
            if ($LASTEXITCODE) { throw "Cannot read $id shot" }
            $scene,$tick=([string]$reading).Split(' ')
            $expect=$shots[$index]
            if ([int]$scene -eq [int]$expect[0] -and [int]$tick -ge [int]$expect[1]) {
                $label=$prefix+'-'+$expect[2]
                if ([int]$scene -eq 6) { Wait-Emulation 850; Save-State $label }
                else { Copy-Item -LiteralPath $state -Destination (Join-Path $run ($label+'.mc0')) }
                Save-Frame $label
                $index++
                if ($index -eq $shots.Count) { return }
            } elseif ([int]$scene -eq 6) { throw "$prefix missed shot $($expect[2])" }
        }
        throw "$prefix did not reach dispatch"
    }
    if ($id -eq 'arrival') {
        # A slow cut can swallow a timed tap. Read the scene, then use
        # regular pad input; never load or change the observed state.
        for ($beat=0; $beat -lt 12; $beat++) {
            Save-State 'transit-probe'
            $scene=& python (Join-Path $Project 'tools/planetfall_gate.py') $Cue (Join-Path $run 'transit-probe.mc0')
            if ($LASTEXITCODE) { throw 'Unable to read the current transit scene' }
            if ([int]$scene -eq 6) { return }
            if ([int]$scene -eq 2) { Press-Key 'A' }
            elseif ([int]$scene -in 3,4,5,7,14) { Press-Key 'START' }
            else { throw "Unexpected scene $scene before arrival" }
        }
        throw 'Briefing was not reached'
    }
    if ($id -notmatch '^r([012])-c([012])$') { throw "Invalid flight $id" }
    $fleet=[int]$Matches[1]; $chapter=[int]$Matches[2]
    $previousStage=-1; $previousLead=-1; $engaged=$false; $gate=$false
    $rec=Join-Path $run "$id.jsonl"; $probe=Join-Path $Project 'tools/flight_probe.py'
    # Packaged proof can ship its matching map beside the CUE, even after a rebuild.
    $linkMap=[IO.Path]::ChangeExtension($Cue,'map')
    if (!(Test-Path -LiteralPath $linkMap)) { throw "Missing link map for captured disc: $linkMap" }
    for ($i=0;$i -lt 60;$i++) {
        Save-State 'flight-sample'
        $row=& python $probe (Join-Path $run 'flight-sample.mc0') $linkMap
        if ($LASTEXITCODE) { throw "Unable to read $id snapshot" }
        Add-Content -LiteralPath $rec -Value $row -Encoding ascii
        $p=$row | ConvertFrom-Json
        if ($p.race -ne $fleet -or $p.chapter -ne $chapter) { throw "Wrong mission in $id : $row" }
        if ($p.result) {
            Wait-Emulation 900; Save-State "$id-debrief"; Save-Frame "$id-debrief"
            if ($p.result -ne 1) { throw "Expedition lost: $id : $row" }
            return
        }
        if ($p.tac_stage -ne $previousStage -or $p.lead -ne $previousLead) {
            if ($p.tac_stage -ne $previousStage) { Save-Frame ("$id-site"+$p.tac_stage) }
            Press-Key 'C'; $previousStage=$p.tac_stage; $previousLead=$p.lead
        }
        if (!$gate -and $p.at_gate) { Save-State "$id-gate"; Save-Frame "$id-gate"; $gate=$true }
        if (!$p.pulse -and ($p.nearby -or $p.at_site)) { Press-Key 'A' }
        if ($p.nearby -and !$engaged) { Save-Frame "$id-contact"; $engaged=$true }
        # Short pushes near the next engagement leave time to use an ability.
        $span=[Math]::Abs($p.site.u-$p.ship.u)
        if (!$gate) { Press-Key 'FAST' 320 }
        elseif ($span -gt 180) { Press-Key 'FAST' 700 } else { Press-Key 'FAST' 380 }
    }
    throw "Flight did not reach extraction: $id; inspect $rec"
}
