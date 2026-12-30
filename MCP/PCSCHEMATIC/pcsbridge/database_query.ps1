param([Parameter(Mandatory=$true)][string]$RequestFile)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false)
$request=Get-Content -LiteralPath $RequestFile -Raw -Encoding UTF8 | ConvertFrom-Json
$connection=$null
$recordset=$null
try {
 $connection=New-Object -ComObject ADODB.Connection
 $connection.Mode=1 # adModeRead; the database is already a private byte-verified snapshot.
 $connection.ConnectionTimeout=10
 $connection.Open("Provider=Microsoft.Jet.OLEDB.4.0;Data Source=$($request.database);")
 $columns=$connection.OpenSchema(4) # adSchemaColumns
 $schema=@()
 while (-not $columns.EOF) {
  if ([string]$columns.Fields.Item('TABLE_NAME').Value -eq [string]$request.table) {
   $schema+=@{name=[string]$columns.Fields.Item('COLUMN_NAME').Value;type=[int]$columns.Fields.Item('DATA_TYPE').Value;position=[int]$columns.Fields.Item('ORDINAL_POSITION').Value}
  }
  $columns.MoveNext()
 }
 $columns.Close()
 if ($schema.Count -eq 0) { throw 'Component table was not found in this snapshot.' }
 $table='['+([string]$request.table).Replace(']',']]')+']'
 if ($request.action -eq 'schema') {
  $recordset=$connection.Execute("SELECT COUNT(*) AS N FROM $table")
  $output=@{ok=$true;columns=@($schema | Sort-Object position);records=[int]$recordset.Fields.Item(0).Value;bits=32}
 } elseif ($request.action -eq 'search') {
  $available=@($schema | ForEach-Object {$_.name})
  $field=[string]$request.field
  if ($available -notcontains $field) { throw 'Search field is not a column of the component table.' }
  $selected=@($request.columns)
  if ($selected.Count -lt 1 -or $selected.Count -gt 20) { throw 'Select between 1 and 20 columns.' }
  foreach ($name in $selected) { if ($available -notcontains [string]$name) { throw 'Selected column was not found.' } }
  $names=@($selected | ForEach-Object { '['+([string]$_).Replace(']',']]')+']' }) -join ','
  $limit=[int]$request.limit
  if ($limit -lt 1 -or $limit -gt 100) { throw 'Limit must be 1-100.' }
  $value=[string]$request.value
  if ($value.Length -lt 1 -or $value.Length -gt 160) { throw 'Search value must be 1-160 characters.' }
  $operator='='
  if ($request.match -eq 'contains') {
   $operator='LIKE'
   $value=$value.Replace('[','[[]').Replace('%','[%]').Replace('_','[_]')
   $value='%'+$value+'%'
  } elseif ($request.match -ne 'exact') { throw 'Search match must be exact or contains.' }
  $command=New-Object -ComObject ADODB.Command
  $command.ActiveConnection=$connection
  $command.CommandType=1 # adCmdText
  $command.CommandTimeout=10
  $where='['+$field.Replace(']',']]')+']'
  $command.CommandText="SELECT TOP $($limit+1) $names FROM $table WHERE $where $operator ?"
  $parameter=$command.CreateParameter('searchValue',202,1,$value.Length,$value) # adVarWChar, input
  $command.Parameters.Append($parameter)
  $recordset=$command.Execute()
  $rows=@()
  while (-not $recordset.EOF -and $rows.Count -le $limit) {
   $row=@{}
   foreach ($name in $selected) {
    $v=$recordset.Fields.Item([string]$name).Value
    $row[[string]$name]=if ($null -eq $v -or $v -is [DBNull]) { $null } elseif ($v -is [bool] -or $v -is [int] -or $v -is [double]) { $v } else { [string]$v }
   }
   $rows+=,$row
   $recordset.MoveNext()
  }
  $more=$rows.Count -gt $limit
  if ($more) { $rows=@($rows | Select-Object -First $limit) }
  $output=@{ok=$true;rows=@($rows);has_more=$more;bits=32;parameterized=$true}
 } else { throw 'Only schema and search are supported.' }
 $output | ConvertTo-Json -Depth 8 -Compress
} catch {
 @{ok=$false;error=@{code='DATABASE_QUERY_FAILED';message=$_.Exception.Message}} | ConvertTo-Json -Depth 5 -Compress
} finally {
 if ($null -ne $recordset) { if ($recordset.State -ne 0) { $recordset.Close() };[Runtime.InteropServices.Marshal]::ReleaseComObject($recordset) | Out-Null }
 if ($null -ne $connection) { if ($connection.State -ne 0) { $connection.Close() };[Runtime.InteropServices.Marshal]::ReleaseComObject($connection) | Out-Null }
}
