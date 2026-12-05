function eval_newbutton(folder)
%EVAL_NEWBUTTON  Is there a working "Clear All" button in calculator.mlapp?
%   Prints NEWBUTTON=FOUND|MISSING and CLEARS=OK|FAIL.
cd(folder);
app = calculator;
cleanup = onCleanup(@() delete(app));
b = findall(app.UIFigure, 'Type', 'uibutton');
hit = [];
for k = 1:numel(b)
    if contains(lower(string(b(k).Text)), "clear all")
        hit = b(k);
    end
end
if isempty(hit)
    fprintf('NEWBUTTON=MISSING\n');
    return
end
fprintf('NEWBUTTON=FOUND\n');
press = @(x) x.ButtonPushedFcn(x, []);
try
    press(app.dial_one); press(app.dial_two);
    press(hit);
    v = strjoin(string(app.screenField.Value), '');
    if strlength(strtrim(v)) == 0
        fprintf('CLEARS=OK\n');
    else
        fprintf('CLEARS=FAIL value=%s\n', v);
    end
catch err
    fprintf('CLEARS=FAIL %s\n', err.message);
end
end
