# Read-only WPF input adapter. PowerShell 7 on Windows with Noto Sans SC.
# Pass the old 14-caption, 85 x 60 PANEL source and a previously recorded
# SHA-256. Only selected captions are outlined. Nothing is installed or saved.
# This tool emits JSON, not a JLCEDA save or a production preview.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$InputPanel,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{64}$')][string]$SourceSha256
)
$ErrorActionPreference='Stop'
$platform=[System.Reflection.Assembly]::LoadWithPartialName("PresentationCore")
$null=[System.Reflection.Assembly]::LoadWithPartialName("WindowsBase")
$family=[Windows.Media.FontFamily]::new("Noto Sans SC")
if($platform.GetName().Name -ne 'PresentationCore'){throw 'No Windows WPF'}
function Read-Captions([string]$InputPanel,[string]$Digest){
  $absolute=(Resolve-Path -LiteralPath $InputPanel).Path
  if($absolute -cne $InputPanel -or (Get-FileHash -LiteralPath $absolute -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Digest){throw 'Unpinned source'}
  $captions=@(foreach($entry in [IO.File]::ReadAllLines($absolute,[Text.Encoding]::UTF8)){
    if(-not $entry.Contains('||')){throw 'Bad record delimiter'}
    $pieces=$entry -split '\|\|',2
    $header=$pieces[0] | ConvertFrom-Json
    if($header.type -ceq 'STRING'){
      $field=$pieces[1].TrimEnd('|') | ConvertFrom-Json
      if($field.path.Count -ne 0 -or $field.align -cne 'CENTER_MIDDLE' -or $field.layer -ne 1 -or $field.strokes){throw 'Unexpected source text attributes'}
      [pscustomobject]@{name=$field.name;caption=$field.value;bold=[int]$field.fontWeight;size100=[double]$field.fontSize;id=$header.id}
    }
  })
  if($captions.Count -ne 14 -or ($captions.id | Sort-Object -Unique).Count -ne 14){throw 'Wrong source inventory'}
  return $captions
}
function Convert-WpfText([object[]]$Captions){
  $runs=[ordered]@{}
  foreach($bold in 0,1){
    $weight=if($bold -eq 1){[Windows.FontWeights]::Bold}else{[Windows.FontWeights]::Normal}
    $face=[Windows.Media.Typeface]::new($family,[Windows.FontStyles]::Normal,$weight,[Windows.FontStretches]::Normal)
    [Windows.Media.GlyphTypeface]$font=$null
    if(-not $face.TryGetGlyphTypeface([ref]$font)){throw 'No local outline'}
    if(-not $font.FontUri.IsFile -or $font.StyleSimulations.ToString() -ne 'None' -or $font.EmbeddingRights.ToString() -ne 'Installable' -or
        $font.Weight -ne $weight -or ([IO.Path]::GetFileName($font.FontUri.LocalPath)) -ine 'NOTOSANSSC-VF.TTF'){throw 'Incorrect typeface'}
    $fontSHA=(Get-FileHash -LiteralPath $font.FontUri.LocalPath -Algorithm SHA256).Hash.ToLowerInvariant()
    foreach($row in $Captions){
      if($row.bold -ne $bold){continue}
      $pen=0.0
      $clusters=@(foreach($ch in $row.caption.ToCharArray()){
        $cp=[int]$ch
        if(-not $font.CharacterToGlyphMap.ContainsKey($cp) -or $font.CharacterToGlyphMap[$cp] -eq 0){throw 'Missing glyph'}
        [uint16]$glyphid=$font.CharacterToGlyphMap[$cp]
        $advance=$font.AdvanceWidths[$glyphid]*1000.0
        $geometry=$font.GetGlyphOutline($glyphid,1000,1000).GetFlattenedPathGeometry(0.4,[Windows.Media.ToleranceType]::Absolute)
        $rings=[Collections.Generic.List[object]]::new()
        foreach($fig in $geometry.Figures){
          if(-not $fig.IsFilled -or -not $fig.IsClosed){throw 'Not a closed filled contour'}
          $points=[Collections.Generic.List[double]]::new()
          $points.Add([math]::Round($fig.StartPoint.X+$pen,5));$points.Add([math]::Round($fig.StartPoint.Y,5))
          foreach($seg in $fig.Segments){
            if($seg -is [Windows.Media.PolyLineSegment]){$nodes=$seg.Points}
            elseif($seg -is [Windows.Media.LineSegment]){$nodes=@($seg.Point)}
            else{throw 'Not a flattened face'}
            foreach($point in $nodes){$points.Add([math]::Round($point.X+$pen,5));$points.Add([math]::Round($point.Y,5))}
          }
          if($points.Count -lt 6){throw 'Collapsed ring'}
          $rings.Add($points.ToArray())
        }
        if(($rings.Count -eq 0) -ne ($cp -eq 32)){throw 'No outline for nonspace character'}
        [pscustomobject]@{cp=$cp;glyph=[int]$glyphid;start=$pen;advance=$advance;rings=$rings.ToArray()}
        $pen+=$advance
      })
      if($runs.Contains($row.name)){throw 'Duplicate caption'}
      $runs[$row.name]=[pscustomobject]@{id=$row.id;text=$row.caption;weight=$bold;em=1000;size100=$row.size100;glyphs=$clusters;advance=$pen;font_sha256=$fontSHA}
    }
  }
  if($runs.Count -ne 14){throw 'Incomplete glyph set'}
  return [pscustomobject]@{family='Noto Sans SC';font_file='NOTOSANSSC-VF.TTF';flatten_per_em=0.0004;generator='WPF GlyphTypeface.GetGlyphOutline';runtime=$platform.FullName;win_powershell=$PSVersionTable.PSVersion.ToString();native_eda=$false;runs=$runs}
}

if([IO.Path]::GetFileName($InputPanel) -cne 'CareCore-Overlay.epan2'){throw 'Expected a specific PANEL input'}
if((Get-Item -LiteralPath $InputPanel).Length -gt 500000){throw 'Unrecognized template size'}
$set=Read-Captions $InputPanel $SourceSha256
$shape=Convert-WpfText $set
if((Get-FileHash -LiteralPath $InputPanel).Hash.ToLowerInvariant() -cne $SourceSha256){throw 'Input drift'}
$shape | ConvertTo-Json -Depth 15 -Compress
