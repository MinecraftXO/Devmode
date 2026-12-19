param(
    [string]$GameDir = 'D:\steam\steamapps\common\A Dance of Fire and Ice'
)

$ErrorActionPreference = 'Stop'
$managedDir = Join-Path $GameDir 'A Dance of Fire and Ice_Data\Managed'
$dnlibPath = Join-Path $managedDir 'UnityModManager\dnlib.dll'
$gameDll = Join-Path $managedDir 'Assembly-CSharp.dll'

[void][System.Reflection.Assembly]::LoadFrom($dnlibPath)
$module = [dnlib.DotNet.ModuleDefMD]::Load($gameDll)

$expected = @{
    GCS = @('get_isDev', 'get_allowDebug')
    RDC = @('get_auto', 'set_auto', 'get_debug', 'set_debug', 'get_useOldAuto', 'set_useOldAuto')
    RDInput = @('get_leftPress', 'get_rightPress', 'get_upPress', 'get_downPress', 'get_holdingControl', 'get_holdingShift', 'get_holdingAlt', 'WentDown')
    scrController = @('get_instance', 'noFail', '_allowDevCached', '_allowDebug')
    # v2.50.79: songposition_minusi = current song position (used to tell whether a tile's appear time has come).
scrConductor = @('song', 'song2', 'song3', 'get_songposition_minusi')
    ADOBase = @('get_isOfficialLevel', 'get_isScnGame', 'get_loader', 'get_conductor', 'GoToLevelEditor')
    PauseMenu = @('RefreshLayout', 'Hide', 'delayedAction')
    scrLevelMaker = @('get_instance', 'leveldata', 'floorAngles', 'bpm_forUnityUseOnly', 'pitch_forUnityUseOnly', 'volume_forUnityUseOnly')
    'ADOFAI.LevelData' = @('.ctor', 'pathData', 'angleData', 'isOldLevel', 'songSettings', 'levelSettings', 'Encode')
    'ADOFAI.LevelEvent' = @('set_Item')
    scnEditor = @('levelToOpenOnLoad')
    scrLoader = @('LoadScene')
    NeoCosmosManager = @('instance', 'IsDLCScene')
    LevelSelectIsland = @('islandType', 'worldTiles', 'speedTrialTiles', 'SelectWorld')
    WorldSelectorTile = @('world', 'island', 'speedTrial', 'levelIcon', 'StartEffect', 'SetIcon')
    scnLevelSelect = @('islands', 'get_chosenplanet', 'JumpToWorldPortal', 'PlanetLandedOnFloor', 'JumpHorizontal', 'JumpVertical', 'Update')
    # v2.50.79: PrepVfx = the per-prepare entry point where the mod hooks the pre-hide (no longer seqID==0 dependent).
    scnGame = @('instance', 'LoadAndPlayLevel', 'PrepVfx')
    # v2.50.79: plusEffects = ffx components on that tile; entryTime = tile time; opacity = track opacity
    # (the guard forces it back to 0); startPos/startRot = the anchor of the spread-out appear animation.
    scrFloor = @('speed', 'isportal', 'freeroam', 'freeroamPosition', 'isLandable', 'collShouldBeEnabled', 'floorIcon', 'UpdateIconSprite', 'TweenOpacity', 'moveTweens', 'plusEffects', 'entryTime', 'opacity', 'opacityVal', 'startPos', 'startRot', 'tweenRot')
    ffxSpeed = @('speed', 'StartEffect')
    ffxFloorAppearPlus = @('animType', 'FloorSetup', 'StartEffect')
    # v2.50.79: startTime/startEffectOffset/triggered decide if a tile is due / already released; cond reads the conductor.
    ffxPlusBase = @('floor', 'duration', 'startTime', 'startEffectOffset', 'triggered', 'cond')
    # v2.50.79: effects = pending effects list (walked by the per-frame guard); ScrubToTime is FloorSetup's only caller.
    scrVfxPlus = @('get_instance', 'effects', 'Reset', 'ScrubToTime', 'Update')
    scrGem = @('move', 'UpdatePosition')
    scrPlanet = @('currfloor', 'MoveToNextFloor', 'MovePlanet')
}

try {
    foreach ($typeName in $expected.Keys) {
        $type = $module.GetTypes() | Where-Object { $_.FullName -eq $typeName -or $_.Name -eq $typeName } | Select-Object -First 1
        if ($null -eq $type) {
            throw "Missing game type: $typeName"
        }

        $memberNames = @($type.Methods.Name) + @($type.Fields.Name)
        foreach ($memberName in $expected[$typeName]) {
            if ($memberNames -notcontains $memberName) {
                throw "Missing game member: $typeName::$memberName"
            }
        }
    }

    $adoBase = $module.GetTypes() | Where-Object { $_.FullName -eq 'ADOBase' } | Select-Object -First 1
    $goToLevelEditor = $adoBase.Methods | Where-Object { $_.Name -eq 'GoToLevelEditor' } | Select-Object -First 1
    if ($goToLevelEditor.IsStatic) {
        throw 'Expected ADOBase.GoToLevelEditor to be an instance method in 3.3.1.'
    }
    $pauseMenu = $module.Types | Where-Object { $_.Name -eq 'PauseMenu' } | Select-Object -First 1
    $refreshLayout = $pauseMenu.Methods | Where-Object { $_.Name -eq 'RefreshLayout' } | Select-Object -First 1
    $officialLevelChecks = @($refreshLayout.Body.Instructions | Where-Object {
        $null -ne $_.Operand -and $_.Operand.ToString() -eq 'System.Boolean ADOBase::get_isOfficialLevel()'
    }).Count
    if ($officialLevelChecks -ne 2) {
        throw "Expected exactly two official-level checks in PauseMenu.RefreshLayout, found $officialLevelChecks"
    }

    $scnGameChecks = @($refreshLayout.Body.Instructions | Where-Object {
        $null -ne $_.Operand -and $_.Operand.ToString() -eq 'System.Boolean ADOBase::get_isScnGame()'
    }).Count
    if ($scnGameChecks -ne 2) {
        throw "Expected exactly two scnGame checks in PauseMenu.RefreshLayout, found $scnGameChecks"
    }

    $chooseCallbackType = $pauseMenu.NestedTypes | Where-Object { $_.Name -eq '<>c__DisplayClass111_0' } | Select-Object -First 1
    if ($null -eq $chooseCallbackType) {
        throw 'Missing PauseMenu Choose callback display class.'
    }
    $callbackMembers = @($chooseCallbackType.Methods.Name) + @($chooseCallbackType.Fields.Name)
    foreach ($memberName in @('<Choose>b__0', '<>4__this', 'buttonType')) {
        if ($callbackMembers -notcontains $memberName) {
            throw "Missing PauseMenu Choose callback member: $memberName"
        }
    }

    $buttonType = $pauseMenu.NestedTypes | Where-Object { $_.Name -eq 'ButtonType' } | Select-Object -First 1
    $levelEditorValue = ($buttonType.Fields | Where-Object { $_.Name -eq 'LevelEditor' } | Select-Object -First 1).Constant.Value
    if ($levelEditorValue -ne 1) {
        throw "Expected PauseMenu.ButtonType.LevelEditor to equal 1, found $levelEditorValue"
    }
    $levelData = $module.GetTypes() | Where-Object { $_.FullName -eq 'ADOFAI.LevelData' } | Select-Object -First 1
    $encode = $levelData.Methods | Where-Object { $_.Name -eq 'EncodeToDictionary' } | Select-Object -First 1
    $pathDataReferences = @($encode.Body.Instructions | Where-Object {
        $null -ne $_.Operand -and $_.Operand.ToString() -eq 'System.String ADOFAI.LevelData::pathData'
    }).Count
    if ($pathDataReferences -lt 1) {
        throw 'LevelData.EncodeToDictionary no longer supports legacy pathData.'
    }

    $levelSelect = $module.GetTypes() | Where-Object { $_.Name -eq 'scnLevelSelect' } | Select-Object -First 1
    $jumpToWorld = $levelSelect.Methods | Where-Object {
        $_.Name -eq 'JumpToWorldPortal' -and $_.MethodSig.Params.Count -eq 3
    } | Select-Object -First 1
    if ($null -eq $jumpToWorld) {
        throw 'Missing scnLevelSelect.JumpToWorldPortal(String, Boolean, Boolean).'
    }

    $island = $module.GetTypes() | Where-Object { $_.Name -eq 'LevelSelectIsland' } | Select-Object -First 1
    $selectWorld = $island.Methods | Where-Object {
        $_.Name -eq 'SelectWorld' -and $_.MethodSig.Params.Count -eq 2
    } | Select-Object -First 1
    if ($null -eq $selectWorld) {
        throw 'Missing LevelSelectIsland.SelectWorld(String, Boolean).'
    }

    # ===== v2.50.79: pin down the root cause behind "Assemble tier can only be hidden at runtime" =====
    # scnGame.PrepVfx(List<scrFloor>, Int32, List<LevelEvent>, Boolean) is the per-prepare entry point.
    # The appear animation's pre-spread is done only by ffxFloorAppearPlus.FloorSetup, and FloorSetup is
    # called only from scrVfxPlus.ScrubToTime; the global scrub inside PrepVfx happens only when seqID == 0
    # (source line 23840-23843). So the "far tiles show up early" entry point is seqID != 0 -- e.g. in the
    # editor, selecting a tile and pressing play passes that tile's seqID down (scnEditor.Play).
    # The mod therefore hides via PrepVfx + a per-frame guard, no longer relying on the ScrubToTime chain.
    # If this call ever disappears, the game changed the chain and the mod patch must be re-checked.
    $scnGameType = $module.GetTypes() | Where-Object { $_.Name -eq 'scnGame' } | Select-Object -First 1
    $prepVfx = $scnGameType.Methods | Where-Object {
        $_.Name -eq 'PrepVfx' -and $_.MethodSig.Params.Count -eq 4
    } | Select-Object -First 1
    if ($null -eq $prepVfx) {
        throw 'Missing scnGame.PrepVfx(List<scrFloor>, Int32, List<LevelEvent>, Boolean).'
    }
    $scrubRefs = @($prepVfx.Body.Instructions | Where-Object {
        $null -ne $_.Operand -and $_.Operand.ToString() -like '*scrVfxPlus::ScrubToTime*'
    }).Count
    if ($scrubRefs -lt 1) {
        throw "scnGame.PrepVfx no longer calls scrVfxPlus.ScrubToTime (found $scrubRefs): the appear-animation pre-hide chain changed, re-check the mod patch."
    }

    Write-Host 'Game contract verified for gameplay, official editor, and island-manager bindings.'
}
finally {
    $module.Dispose()
}