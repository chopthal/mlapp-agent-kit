function [S, notes] = mlapp_model_load(matPath, assetsDir)
%MLAPP_MODEL_LOAD  LOAD an appModel.mat and fail on any warning except known-harmless ones.
%   [S, notes] = mlapp_model_load(matPath, assetsDir)
%
%   Loads from inside ASSETSDIR (normally the folder that holds the .mlapp), so
%   icons and images referenced by components are found. If an image file is
%   still missing, MATLAB warns "File 'x.png' is not on the MATLAB or specified
%   path." (ids MATLAB:ui:*:invalidIconNotInPath). That warning is reported as a
%   note, not a failure: re-saving such a model kept the component data
%   byte-for-byte (tested on R2022a). Every other warning is an error, e.g.
%   MATLAB:dispatcher:UnresolvedFunctionHandle when the file was saved by a
%   newer release.
%
%   Warnings are read with LASTWARN (EVALC does not capture all of them). To
%   see warnings hidden behind a harmless one, each harmless id is switched off
%   and the file is loaded again.

if nargin < 2 || isempty(assetsDir), assetsDir = pwd; end
here = pwd;
back = onCleanup(@() cd(here));
cd(char(assetsDir));
state = warning;
restore = onCleanup(@() warning(state));
notes = {};
for attempt = 1:25
    lastwarn('');
    S = load(char(matPath));
    [msg, id] = lastwarn;
    if isempty(msg)
        break
    end
    if ~isempty(regexp(id, '^MATLAB:ui:\w+:invalidIconNotInPath$', 'once'))
        notes{end + 1} = msg; %#ok<AGROW>
        warning('off', id);
        continue
    end
    error('mlapp:loadWarning', 'load warning (%s): %s', id, msg);
end
for k = 1:numel(notes)
    fprintf('NOTE (harmless, image not found from %s): %s\n', char(assetsDir), notes{k});
end
end
