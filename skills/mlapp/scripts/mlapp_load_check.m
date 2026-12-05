function ok = mlapp_load_check(mlappPath, assetsDir)
%MLAPP_LOAD_CHECK  Ask MATLAB itself whether a .mlapp can be read.
%   ok = mlapp_load_check('C:/path/App.mlapp')
%   ok = mlapp_load_check('C:/out/App.mlapp', 'C:/app/folder/with/icons')
%
%   Runs from ASSETSDIR (default: the folder of the .mlapp) so the app's
%   icons and images are found.
%   1. App Designer's own file reader (when this release has it) reads the
%      class code and the design data.
%   2. appdesigner/appModel.mat is loaded; any warning fails, except a
%      missing image file (reported as a note, see mlapp_model_load.m).
%   3. The expected variables (components, code, appData) must be present and
%      code.ClassName must equal the file name.
%   Prints MLAPP_KIT_LOAD_OK on success. Read only: nothing is written
%   except a temporary unzip that is deleted afterwards.

ok = false;
mlappPath = char(java.io.File(char(mlappPath)).getAbsolutePath());
assert(isfile(mlappPath), 'mlapp_load_check:missing', 'File not found: %s', mlappPath);
if nargin < 2 || isempty(assetsDir), assetsDir = fileparts(mlappPath); end
fprintf('MATLAB %s\n', version);

% 1. product reader (internal API; present in R2022a, may move in other releases)
readerName = 'appdesigner.internal.serialization.FileReader';
if exist(readerName, 'class') == 8
    here = pwd;
    cd(char(assetsDir));
    try
        r = feval(readerName, mlappPath);
        codeText = r.readMATLABCodeText();
        evalc('data = r.readAppDesignerData();');  % its load warnings are judged in step 2
        cd(here);
    catch err
        cd(here);
        rethrow(err);
    end
    fprintf('product reader: code %d chars, design data fields: %s\n', ...
        strlength(string(codeText)), strjoin(fieldnames(data)', ', '));
else
    fprintf('product reader: not available in this release (skipped)\n');
end

% 2. load appModel.mat, warnings are failures
tmp = tempname;
mkdir(tmp);
cleanup = onCleanup(@() rmdir(tmp, 's'));
files = unzip(mlappPath, tmp);
mat = fullfile(tmp, 'appdesigner', 'appModel.mat');
assert(isfile(mat), 'mlapp_load_check:noModel', 'No appdesigner/appModel.mat in %s (%d entries)', mlappPath, numel(files));
S = mlapp_model_load(mat, assetsDir);

% 3. expected content
need = {'components', 'code', 'appData'};
missing = need(~isfield(S, need));
assert(isempty(missing), 'mlapp_load_check:fields', 'appModel.mat lacks: %s', strjoin(missing, ', '));
assert(isfield(S.code, 'ClassName'), 'mlapp_load_check:className', 'code.ClassName missing');
[~, stem] = fileparts(mlappPath);
if ~strcmp(S.code.ClassName, stem)
    error('mlapp_load_check:nameMismatch', 'ClassName %s differs from file name %s (App Designer may treat it as another app)', S.code.ClassName, stem);
end
nCb = 0;
if isfield(S.code, 'Callbacks'), nCb = numel(S.code.Callbacks); end
fprintf('appModel.mat: ClassName=%s, %d callbacks\n', S.code.ClassName, nCb);
fprintf('MLAPP_KIT_LOAD_OK\n');
ok = true;
end
