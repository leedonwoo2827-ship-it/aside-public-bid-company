# HWP 5.0(OLE) 본문 글자 추출기. 한글 프로그램·python·node 없이 PowerShell 7만으로 돈다.
# 사용: pwsh -File hwp5_extract.ps1 <규정.hwp> <규정.txt>
# 주의: 16진 상수(0xFFFFFFFA 등)는 PowerShell에서 음수가 되므로 10진 4294967290으로 쓴다.
#       변수 이름 $in 은 쓰지 않는다(스트림 생성이 실패한다). MemoryStream/DeflateStream은 ::new()로 만든다.
param([string]$In,[string]$Out)
[byte[]]$b=[IO.File]::ReadAllBytes($In)
$ss=1 -shl [BitConverter]::ToUInt16($b,30)
$mss=1 -shl [BitConverter]::ToUInt16($b,32)
$nfat=[BitConverter]::ToUInt32($b,44)
$dirStart=[BitConverter]::ToUInt32($b,48)
$cutoff=[BitConverter]::ToUInt32($b,56)
$miniFatStart=[BitConverter]::ToUInt32($b,60)
$difStart=[BitConverter]::ToUInt32($b,68)
$ndif=[BitConverter]::ToUInt32($b,72)
function SecOff($i){ ($i+1)*$ss }
$difat=New-Object System.Collections.Generic.List[uint32]
for($i=0;$i -lt 109;$i++){ $v=[BitConverter]::ToUInt32($b,76+4*$i); if($v -lt 4294967290){$difat.Add($v)} }
$d=$difStart
for($k=0;$k -lt $ndif;$k++){ $o=SecOff $d; for($i=0;$i -lt ($ss/4-1);$i++){ $v=[BitConverter]::ToUInt32($b,$o+4*$i); if($v -lt 4294967290){$difat.Add($v)} }; $d=[BitConverter]::ToUInt32($b,$o+$ss-4) }
$fat=New-Object System.Collections.Generic.List[uint32]
foreach($s in $difat){ $o=SecOff $s; for($i=0;$i -lt $ss/4;$i++){ $fat.Add([BitConverter]::ToUInt32($b,$o+4*$i)) } }
function ReadChain($start,$size){
  $ms=New-Object IO.MemoryStream
  $s=$start
  while($s -lt 4294967290){ $ms.Write($b,(SecOff $s),$ss); $s=$fat[$s] }
  $arr=$ms.ToArray(); if($size -ge 0 -and $size -lt $arr.Length){ $arr=[byte[]]$arr[0..($size-1)] }
  ,$arr
}
$dir=ReadChain $dirStart -1
$entries=@()
for($i=0;$i -lt $dir.Length/128;$i++){
  $o=$i*128; $nl=[BitConverter]::ToUInt16($dir,$o+64)
  if($nl -le 0){continue}
  $name=[Text.Encoding]::Unicode.GetString($dir,$o,$nl-2)
  $entries += [pscustomobject]@{Id=$i;Name=$name;Type=$dir[$o+66];Left=[BitConverter]::ToUInt32($dir,$o+68);Right=[BitConverter]::ToUInt32($dir,$o+72);Child=[BitConverter]::ToUInt32($dir,$o+76);Start=[BitConverter]::ToUInt32($dir,$o+116);Size=[BitConverter]::ToUInt32($dir,$o+120)}
}
$root=$entries | ? {$_.Type -eq 5}
$miniStream=ReadChain $root.Start $root.Size
$miniFat=New-Object System.Collections.Generic.List[uint32]
$ms2=ReadChain $miniFatStart -1
for($i=0;$i -lt $ms2.Length/4;$i++){ $miniFat.Add([BitConverter]::ToUInt32($ms2,4*$i)) }
function ReadEntry($e){
  if($e.Size -lt $cutoff){
    $m=New-Object IO.MemoryStream; $s=$e.Start
    while($s -lt 4294967290){ $m.Write($miniStream,$s*$mss,$mss); $s=$miniFat[$s] }
    $a=$m.ToArray(); ,($a[0..($e.Size-1)])
  } else { ReadChain $e.Start $e.Size }
}
function Walk($id,$path,$res){
  if($id -ge 4294967290){return}
  $e=$entries | ? {$_.Id -eq $id}
  Walk $e.Left $path $res
  $res.Add([pscustomobject]@{Path="$path/$($e.Name)";E=$e})
  if($e.Type -eq 1){ Walk $e.Child "$path/$($e.Name)" $res }
  Walk $e.Right $path $res
}
$res=New-Object System.Collections.Generic.List[object]
Walk $root.Child "" $res
$res | % { Write-Host $_.Path $_.E.Size }
$hdr=ReadEntry (($res | ? {$_.Path -eq '/FileHeader'}).E)
$flags=[BitConverter]::ToUInt32($hdr,36)
$compressed=($flags -band 1) -ne 0
Write-Host "compressed=$compressed encrypted=$(($flags -band 2) -ne 0)"
$sb=New-Object Text.StringBuilder
$secs=$res | ? {$_.Path -like '/BodyText/Section*'} | sort Path
foreach($sec in $secs){
  [byte[]]$raw=ReadEntry $sec.E
  if($compressed){
    $msi=[IO.MemoryStream]::new($raw); $ds=[IO.Compression.DeflateStream]::new($msi,[IO.Compression.CompressionMode]::Decompress); $o=New-Object IO.MemoryStream; $ds.CopyTo($o); $data=$o.ToArray()
  } else { $data=$raw }
  $p=0
  while($p -lt $data.Length){
    $h=[BitConverter]::ToUInt32($data,$p); $p+=4
    $tag=$h -band 0x3FF; $lvl=($h -shr 10) -band 0x3FF; $len=($h -shr 20)
    if($len -eq 0xFFF){ $len=[BitConverter]::ToUInt32($data,$p); $p+=4 }
    if($tag -eq 67){
      $q=$p; $end=$p+$len
      while($q -lt $end){
        $c=[BitConverter]::ToUInt16($data,$q)
        if($c -ge 32){ [void]$sb.Append([char]$c); $q+=2 }
        elseif($c -in 1,2,3,4,5,6,7,8,9,11,12,14,15,16,17,18,19,20,21,22,23){ if($c -eq 9){[void]$sb.Append("`t")}; $q+=16 }
        elseif($c -eq 10 -or $c -eq 13){ [void]$sb.Append("`n"); $q+=2 }
        else { $q+=2 }
      }
      [void]$sb.Append("`n")
    }
    $p+=$len
  }
}
[IO.File]::WriteAllText($Out,$sb.ToString(),(New-Object Text.UTF8Encoding($false)))
Write-Host "chars: $($sb.Length)"





