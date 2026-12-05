function mlapp_dirty_check(mlappPath, outDir, assetsDir, timeoutSec)
%MLAPP_DIRTY_CHECK  Open an app in App Designer and report whether it shows `*`.
%   Runs inside an interactive MATLAB session (App Designer needs its web
%   window; it does not start under -batch). Called by mlapp_dirty_check.py,
%   which copies the app to a scratch folder first, so nothing is ever saved
%   over your file. Writes outDir/result.txt (MLAPP_KIT_DIRTY=0|1, ...).
%
%   The verdict is App Designer's own flag (AppModel.IsDirty). To show WHY,
%   a probe on the path records each code text App Designer hashes on load
%   (its file code and the code it regenerated from appModel.mat) into
%   outDir/hash_NN.m; the Python side diffs them. The probe is installed only
%   when the release has the hashing helper and the probe reproduces its hash.
%   Always ends with `exit force` (never saves).
if nargin < 4 || isempty(timeoutSec), timeoutSec = 240; end
fid = fopen(fullfile(outDir, 'result.txt'), 'w', 'n', 'UTF-8');
try
    fprintf(fid, 'MATLAB_RELEASE=R%s\n', version('-release'));
    if nargin >= 3 && ~isempty(assetsDir) && isfolder(assetsDir)
        addpath(assetsDir);
    end
    fprintf(fid, 'PROBE=%d\n', installProbe(mlappPath, outDir));
    appdesigner(char(mlappPath));
    env = appdesigner.internal.application.getAppDesignEnvironment();
    m = [];
    t0 = tic;
    while toc(t0) < timeoutSec && isempty(m)
        pause(1);
        kids = env.AppDesignerModel.Children;
        for k = 1:numel(kids)
            if strcmpi(normPath(kids(k).FullFileName), normPath(mlappPath)), m = kids(k); end
        end
    end
    if isempty(m)
        error('mlapp:timeout', 'App Designer did not open the app within %d s', timeoutSec);
    end
    % IsDirty is set after the client compares hashes; wait until it is set and steady
    last = []; stable = 0;
    while toc(t0) < timeoutSec && stable < 15
        pause(1);
        cur = m.IsDirty;
        if ~isempty(cur) && isequal(cur, last), stable = stable + 1; else, stable = 0; last = cur; end
    end
    if stable < 15
        error('mlapp:timeout', 'App Designer did not settle within %d s', timeoutSec);
    end
    fprintf(fid, 'MLAPP_KIT_DIRTY=%d\n', logical(m.IsDirty));
catch err
    fprintf(fid, 'MLAPP_KIT_DIRTY_ERROR=%s\n', regexprep(err.message, '\s+', ' '));
end
fclose(fid);
exit force
end

function ok = installProbe(mlappPath, outDir)
% Shadow appdesigner.internal.codegeneration.createFileHash with a probe that
% records its input. Only if the product helper exists and the probe's hash
% matches the product's for this app's file code.
ok = false;
try
    code = appdesigner.internal.codegeneration.getAppFileCode(char(mlappPath));
    want = appdesigner.internal.codegeneration.createFileHash(code);
    probeRoot = fullfile(outDir, 'probe');
    pkg = fullfile(probeRoot, '+appdesigner', '+internal', '+codegeneration');
    mkdir(pkg);
    src = {
        'function hash = createFileHash(appCode)'
        '% mlapp-kit probe: record the code App Designer hashes, then hash it the same way.'
        'd = getappdata(groot, ''MLAPP_KIT_HASH_DUMP'');'
        'c = appdesigner.internal.codegeneration.removeNonExecutingCode(appCode);'
        'if ~isempty(d)'
        '    n = numel(dir(fullfile(d, ''hash_*.m''))) + 1;'
        '    f = fopen(fullfile(d, sprintf(''hash_%02d.m'', n)), ''w'', ''n'', ''UTF-8'');'
        '    fwrite(f, unicode2native(char(c), ''UTF-8'')); fclose(f);'
        'end'
        'g = matlab.internal.crypto.BasicDigester("DeprecatedSHA1");'
        'hash = sprintf(''%.2x'', double(g.computeDigest([''string:'', num2str(length(c)), '':'', c])));'
        'end'};
    f = fopen(fullfile(pkg, 'createFileHash.m'), 'w');
    fprintf(f, '%s\n', src{:});
    fclose(f);
    addpath(probeRoot, '-begin');
    rehash path;
    if strcmp(appdesigner.internal.codegeneration.createFileHash(code), want)
        f = fopen(fullfile(outDir, 'file_code.m'), 'w', 'n', 'UTF-8');
        fwrite(f, unicode2native(char(appdesigner.internal.codegeneration.removeNonExecutingCode(code)), 'UTF-8'));
        fclose(f);
        setappdata(groot, 'MLAPP_KIT_HASH_DUMP', outDir);
        ok = true;
    else
        rmpath(probeRoot);
    end
catch
    ok = false;
end
end

function p = normPath(p)
p = strrep(char(p), '\', '/');
end
