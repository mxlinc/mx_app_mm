#!/usr/bin/env pwsh

$ExcelFile = "C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\Master Pack List.xlsx"
$OutputFile = "C:\Projects\mx_app_mm\insert_mm_work.sql"

$data = Import-Excel -Path $ExcelFile

function Escape-SqlString {
    param([string]$str)
    return $str -replace "'", "''"
}

$inserts = @()
$inserts += "-- Generated INSERT statements for mm.mm_work"
$inserts += "-- Source: Master Pack List.xlsx"
$inserts += ""

foreach ($row in $data) {
    $wType    = Escape-SqlString $row.w_type
    $wSub     = Escape-SqlString $row.w_sub
    $wTopic   = Escape-SqlString $row.w_topic
    $wFile    = Escape-SqlString $row.w_file
    $wDisplay = Escape-SqlString $row.w_display
    
    $inserts += "INSERT INTO mm.mm_work (w_type, w_sub, w_topic, w_file, w_display) VALUES ('$wType', '$wSub', '$wTopic', '$wFile', '$wDisplay');"
}

$inserts | Out-File -FilePath $OutputFile -Encoding UTF8
Write-Host "✅ SQL file created: $OutputFile ($($data.Count) inserts)"
