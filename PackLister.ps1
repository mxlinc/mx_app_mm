#!/usr/bin/env pwsh

<#
.SYNOPSIS
    Scans packs folder structure and generates Excel file for database import.
    
.DESCRIPTION
    Traverses:
      packs/
        english/ or math/
          w_topic_name/
            w_file_name/
    
    Creates an Excel file with columns:
      w_type | w_sub | w_topic | w_file

.EXAMPLE
    .\PackLister.ps1
#>

# ── Configuration ─────────────────────────────────────────────────────────────
$BaseDir = "C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online"
$PacksFolder = Join-Path $BaseDir "packs"
$OutputFile = Join-Path $BaseDir "packsForDb.xlsx"

# ── Colors ────────────────────────────────────────────────────────────────────
$Green = "`e[32m"
$Yellow = "`e[33m"
$Red = "`e[31m"
$Cyan = "`e[36m"
$Reset = "`e[0m"

Write-Host "${Cyan}📦 Pack Lister${Reset}"
Write-Host "   Source: $PacksFolder"
Write-Host "   Output: $OutputFile"
Write-Host ""

# ── Validate source ───────────────────────────────────────────────────────────
if (-not (Test-Path $PacksFolder -PathType Container)) {
    Write-Host "${Red}❌ Packs folder not found: $PacksFolder${Reset}"
    exit 1
}

# ── Scan folder structure ─────────────────────────────────────────────────────
$data = @()
$wType = "packs"

# Get subject folders (english, math)
$subjectFolders = Get-ChildItem -Path $PacksFolder -Directory -ErrorAction SilentlyContinue
Write-Host "${Yellow}Scanning subjects...${Reset}"

foreach ($subjectFolder in $subjectFolders) {
    $wSub = $subjectFolder.Name
    Write-Host "  $wSub"
    
    # Get topic folders
    $topicFolders = Get-ChildItem -Path $subjectFolder.FullName -Directory -ErrorAction SilentlyContinue
    
    foreach ($topicFolder in $topicFolders) {
        $wTopic = $topicFolder.Name
        
        # Get file folders
        $fileFolders = Get-ChildItem -Path $topicFolder.FullName -Directory -ErrorAction SilentlyContinue
        
        foreach ($fileFolder in $fileFolders) {
            $wFile = $fileFolder.Name
            
            # Add row
            $data += [PSCustomObject]@{
                w_type  = $wType
                w_sub   = $wSub
                w_topic = $wTopic
                w_file  = $wFile
            }
        }
    }
}

Write-Host ""
Write-Host "${Yellow}Found $($data.Count) items${Reset}"

# ── Export to Excel ───────────────────────────────────────────────────────────
if ($data.Count -eq 0) {
    Write-Host "${Red}❌ No items found in packs folder${Reset}"
    exit 1
}

try {
    # Check if ImportExcel module is available
    $importExcelAvailable = $null -ne (Get-Command Export-Excel -ErrorAction SilentlyContinue)
    
    if ($importExcelAvailable) {
        # Use ImportExcel if available (prettier formatting)
        $data | Export-Excel -Path $OutputFile -WorksheetName "Packs" -AutoSize -FreezeTopRow -ShowError
        Write-Host "${Green}✅ Excel file created: $OutputFile${Reset}"
    } else {
        # Fallback: Use CSV import method with Excel (slower but works)
        Write-Host "${Yellow}⚠️  ImportExcel module not found, using CSV method...${Reset}"
        
        # Save as CSV first
        $csvFile = $OutputFile -replace '\.xlsx$', '.csv'
        $data | Export-Csv -Path $csvFile -NoTypeInformation -Encoding UTF8
        
        # Convert CSV to XLSX using Excel COM
        $excel = New-Object -ComObject Excel.Application
        $excel.Visible = $false
        
        $workbook = $excel.Workbooks.Open($csvFile)
        $workbook.SaveAs($OutputFile, 51)  # 51 = xlOpenXMLWorkbook (.xlsx)
        $workbook.Close()
        $excel.Quit()
        
        [System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) | Out-Null
        Remove-Item $csvFile
        
        Write-Host "${Green}✅ Excel file created: $OutputFile${Reset}"
    }
    
    Write-Host ""
    Write-Host "${Green}Columns: w_type | w_sub | w_topic | w_file${Reset}"
    Write-Host "${Green}Rows: $($data.Count)${Reset}"
    
} catch {
    Write-Host "${Red}❌ Error creating Excel file: $_${Reset}"
    exit 1
}
