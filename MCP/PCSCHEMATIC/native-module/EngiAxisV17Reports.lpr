library EngiAxisV17Reports;
{$mode delphi}
{$H+}
{$interfaces com}

{ Original implementation of the documented legacy PCSCHEMATIC plugin ABI.
  No vendor implementation or generated vendor interop unit is linked. }
uses Windows, ActiveX, SysUtils, Variants, ComObj;

type
  TProgress = procedure (MicroPercentDone: Integer; var Abort: Boolean; const Msg: ShortString) of object;
  IPCsModule = interface(IUnknown)
    ['{B3CB132D-83BB-4A6C-A7A3-7B3A85694ED5}']
    function GetParams: ShortString;
    procedure SetParams(const Value: ShortString);
    function GetProgress: TProgress;
    procedure SetProgress(const Value: TProgress);
    function GetInteractive: Boolean;
    procedure SetInteractive(const Value: Boolean);
    procedure SetWindow(Value: HWND);
    procedure SetApplication(Value: IDispatch);
    procedure SetDirectories(A, B: ShortString);
    function LastError: ShortString;
    function Execute: Boolean;
  end;
  IPCsLists2 = interface(IDispatch)
    ['{5321BF67-C846-444E-ABB6-36CF6CA8C0F3}']
    function CreateConnectionList(const Params: WideString): IUnknown; safecall;
    procedure UpdateLists(PageFunction: Integer); safecall;
  end;
  TModule = class(TInterfacedObject, IPCsModule)
  private
    FParams: ShortString;
    FApp: IDispatch;
  public
    function GetParams: ShortString;
    procedure SetParams(const Value: ShortString);
    function GetProgress: TProgress;
    procedure SetProgress(const Value: TProgress);
    function GetInteractive: Boolean;
    procedure SetInteractive(const Value: Boolean);
    procedure SetWindow(Value: HWND);
    procedure SetApplication(Value: IDispatch);
    procedure SetDirectories(A, B: ShortString);
    function LastError: ShortString;
    function Execute: Boolean;
  end;

function ReadValue(const FileName, Section, Key: WideString): WideString;
var Buffer: array[0..2047] of WideChar;
begin
  FillChar(Buffer, SizeOf(Buffer), 0);
  GetPrivateProfileStringW(PWideChar(Section), PWideChar(Key), '', @Buffer[0], Length(Buffer), PWideChar(FileName));
  Result := WideString(PWideChar(@Buffer[0]));
end;

procedure WriteValue(const FileName, Key, Value: WideString);
begin
  if not WritePrivateProfileStringW('result', PWideChar(Key), PWideChar(Value), PWideChar(FileName)) then
    raise Exception.Create('Cannot write owned result receipt');
end;

function TModule.GetParams: ShortString; begin Result := FParams; end;
procedure TModule.SetParams(const Value: ShortString); begin FParams := Value; end;
function TModule.GetProgress: TProgress; begin Result := nil; end;
procedure TModule.SetProgress(const Value: TProgress); begin end;
function TModule.GetInteractive: Boolean; begin Result := False; end;
procedure TModule.SetInteractive(const Value: Boolean); begin end;
procedure TModule.SetWindow(Value: HWND); begin end;
procedure TModule.SetDirectories(A, B: ShortString); begin end;
procedure TModule.SetApplication(Value: IDispatch); begin FApp := Value; end;
function TModule.LastError: ShortString; begin Result := ''; end;

function TModule.Execute: Boolean;
var
  Param, RawFunctions, OneFunction: AnsiString;
  RequestFile, Folder, OwnerFile, ResultFile, Nonce, Expected, Actual: WideString;
  Start, Stop, Func, I: Integer;
  App, Doc, Drawing, Lists: OleVariant;
  Raw: IUnknown;
  NativeDispatch: IDispatch;
  List2: IPCsLists2;
  CanWrite: Boolean;
begin
  { True means module work finished and can unload; operation truth is in receipt.
    No modal UI and no raised exception is allowed to escape into the CAD host. }
  Result := True;
  CanWrite := False;
  try
    Param := AnsiString(FParams);
    Start := Pos('EARequest=', Param);
    if Start = 0 then Exit;
    Inc(Start, 10);
    Stop := Start;
    while (Stop <= Length(Param)) and (Param[Stop] <> ';') do Inc(Stop);
    RequestFile := WideString(Copy(Param, Start, Stop - Start));
    if (Length(RequestFile) = 0) or (Length(RequestFile) > 220) then Exit;
    for I := 1 to Length(RequestFile) do if Ord(RequestFile[I]) > 127 then Exit;
    Folder := ExtractFilePath(RequestFile);
    if ExtractFileName(RequestFile) <> 'request.ini' then Exit;
    OwnerFile := Folder + 'owner.ini';
    ResultFile := Folder + 'result.ini';
    Nonce := ReadValue(RequestFile, 'request', 'nonce');
    if (Length(Nonce) <> 32) or (ReadValue(OwnerFile, 'owner', 'nonce') <> Nonce) then Exit;
    if ReadValue(OwnerFile, 'owner', 'purpose') <> 'engiaxis-v17-owned-report-module' then Exit;
    if ReadValue(RequestFile, 'request', 'pid') <> WideString(IntToStr(GetCurrentProcessId)) then Exit;
    if ReadValue(OwnerFile, 'owner', 'pid') <> WideString(IntToStr(GetCurrentProcessId)) then Exit;
    if not FileExists(ResultFile) then Exit;
    CanWrite := True;
    WriteValue(ResultFile, 'nonce', Nonce);
    WriteValue(ResultFile, 'pid', WideString(IntToStr(GetCurrentProcessId)));
    WriteValue(ResultFile, 'status', 'STARTED');
    if FApp = nil then raise Exception.Create('No vendor-provided application interface');
    WriteValue(ResultFile, 'phase', 'application-interface');
    if IUnknown(FApp).QueryInterface(IDispatch, NativeDispatch) <> S_OK then raise Exception.Create('Application does not support native IDispatch');
    App := NativeDispatch;
    WriteValue(ResultFile, 'phase', 'active-document');
    Doc := App.ActiveDocument;
    Actual := WideString(Doc.FullName);
    Expected := ReadValue(RequestFile, 'request', 'document');
    WriteValue(ResultFile, 'document', Actual);
    if (Expected = '') or (lstrcmpiW(PWideChar(Actual), PWideChar(Expected)) <> 0) then
      raise Exception.Create('Active document differs from the owned request');
    Drawing := Doc.Drawing;
    WriteValue(ResultFile, 'phase', 'drawing-lists');
    Lists := Drawing.Lists;
    if VarType(Lists) <> varDispatch then raise Exception.Create('Vendor lists are not IDispatch');
    Raw := IUnknown(IDispatch(TVarData(Lists).VDispatch));
    if Raw.QueryInterface(IPCsLists2, List2) <> S_OK then raise Exception.Create('V17 Lists2 not available in process');
    WriteValue(ResultFile, 'phase', 'update-lists');
    RawFunctions := AnsiString(ReadValue(RequestFile, 'request', 'functions'));
    if (RawFunctions = '') or (Length(RawFunctions) > 32) then raise Exception.Create('Invalid report-function set');
    I := 0;
    while RawFunctions <> '' do
    begin
      Start := Pos(',', RawFunctions);
      if Start = 0 then Start := Length(RawFunctions) + 1;
      OneFunction := Copy(RawFunctions, 1, Start - 1);
      Delete(RawFunctions, 1, Start);
      Func := StrToInt(OneFunction);
      if not (Func in [3,4,6,7,8,9]) then raise Exception.Create('Report function outside native allowlist');
      if I >= 6 then raise Exception.Create('Too many report functions');
      if lstrcmpiW(PWideChar(WideString(App.ActiveDocument.FullName)), PWideChar(Expected)) <> 0 then
        raise Exception.Create('Active document changed before update');
      List2.UpdateLists(Func);
      Inc(I);
    end;
    WriteValue(ResultFile, 'calls', WideString(IntToStr(I)));
    WriteValue(ResultFile, 'status', 'PASS');
  except
    on E: Exception do
      if CanWrite then
      begin
        try
          WriteValue(ResultFile, 'message', WideString(E.ClassName + ': ' + E.Message));
          WriteValue(ResultFile, 'status', 'FAIL');
        except
          { Caller detects absent/incomplete receipt. Never display host UI. }
        end;
      end;
  end;
  List2 := nil;
  Raw := nil;
  NativeDispatch := nil;
  VarClear(Lists); VarClear(Drawing); VarClear(Doc); VarClear(App);
end;

function LoadModule: IPCsModule; stdcall;
begin
  Result := TModule.Create;
end;

exports
  LoadModule name 'LoadPCschematicPlugin',
  LoadModule name 'LoadPCschematicPlugin2';
begin
end.
