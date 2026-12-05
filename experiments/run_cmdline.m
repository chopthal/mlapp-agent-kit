function run_cmdline(folder, appName)
%RUN_CMDLINE  Run an app by name from the command line and report the marker.
%   Prints RUN_MARK=<value> ([] = startup marker not executed).
cd(folder);
if isappdata(groot, 'MLAPP_KIT_MARK'), rmappdata(groot, 'MLAPP_KIT_MARK'); end
fprintf('which: %s\n', which(appName));
app = feval(appName);
drawnow;
m = [];
if isappdata(groot, 'MLAPP_KIT_MARK'), m = getappdata(groot, 'MLAPP_KIT_MARK'); end
fprintf('RUN_MARK=%s\n', mat2str(m));
delete(app);
end
