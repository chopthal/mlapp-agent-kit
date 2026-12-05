function mlapp_sync_model(workDir, planJson, assetsDir)
%MLAPP_SYNC_MODEL  Write code pieces into appModel.mat through MATLAB.
%   mlapp_sync_model('work/App', 'work/App/.mlapp-kit-plan.json', 'folder/of/App.mlapp')
%
%   ASSETSDIR is where the app's icons/images live (the folder of the source
%   .mlapp); loading from there avoids missing-image warnings.
%
%   The plan is made by mlapp_sync.py from matlab/document.xml. Only the
%   `code` struct is changed (ClassName, EditableSectionCode, existing
%   callback bodies, startup body). Components, appData and everything else
%   are written back exactly as LOAD returned them (SAVE -STRUCT).
%   Cell orientation (Nx1 vs 1xN) follows what the file already uses.

workDir = char(java.io.File(char(workDir)).getAbsolutePath());
matPath = fullfile(workDir, 'appdesigner', 'appModel.mat');
assert(isfile(matPath), 'mlapp_sync_model:noModel', 'Missing %s', matPath);
plan = jsondecode(fileread(char(planJson)));

if nargin < 3, assetsDir = ''; end
fprintf('MATLAB_RELEASE=R%s\n', version('-release'));
S = mlapp_model_load(matPath, assetsDir);
code = S.code;
% this file's cell orientation: R2019a-era files store Nx1, newer ones 1xN
asRow = isfield(code, 'EditableSectionCode') && size(code.EditableSectionCode, 1) == 1 ...
    && numel(code.EditableSectionCode) > 1;

if isfield(plan, 'ClassName') && ~isempty(plan.ClassName)
    code.ClassName = char(plan.ClassName);
end
if isfield(plan, 'EditableSectionCode')
    code.EditableSectionCode = shapeLike(toLines(plan.EditableSectionCode), asRow);
end
if isfield(plan, 'Startup') && isfield(code, 'StartupCallback')
    code.StartupCallback.Code = shapeLike(toLines(plan.Startup), asRow);
end
nSet = 0;
if isfield(plan, 'Callbacks') && isfield(code, 'Callbacks')
    names = fieldnames(plan.Callbacks);
    for k = 1:numel(names)
        idx = find(strcmp({code.Callbacks.Name}, names{k}), 1);
        if isempty(idx)
            warning('mlapp_sync_model:unknownCallback', ...
                'Callback %s is not in appModel.mat; adding callbacks needs App Designer.', names{k});
            continue
        end
        code.Callbacks(idx).Code = shapeLike(toLines(plan.Callbacks.(names{k})), asRow);
        nSet = nSet + 1;
    end
end

S.code = code;
save(matPath, '-struct', 'S', '-v7');

% read back what we wrote
S2 = mlapp_model_load(matPath, assetsDir);
assert(isequal(S2.code, code), 'mlapp_sync_model:roundTrip', 'code struct changed on reload');
fprintf('MLAPP_KIT_SYNC_OK ClassName=%s callbacks=%d\n', code.ClassName, nSet);
end

function c = toLines(v)
% JSON array of strings -> cell of char rows; [] or "" -> {''}
if isempty(v)
    c = {''};
elseif ischar(v) || isstring(v)
    c = cellstr(v);
else
    c = cellfun(@char, v, 'UniformOutput', false);
end
end

function c = shapeLike(c, asRow)
c = c(:);
if asRow
    c = c.';
end
end
