function eval_behavior(folder)
%EVAL_BEHAVIOR  Drive calculator.mlapp in FOLDER: '=' on an empty screen, then C 1 + 2 =.
%   Prints EMPTY_EQUAL=OK|ERROR and SUM=<screen text>.
cd(folder);
app = calculator;
cleanup = onCleanup(@() delete(app));
press = @(b) b.ButtonPushedFcn(b, []);
try
    press(app.dial_equal);
    fprintf('EMPTY_EQUAL=OK\n');
catch err
    fprintf('EMPTY_EQUAL=ERROR %s\n', err.message);
end
try
    press(app.CButton);
    press(app.dial_one); press(app.dial_add); press(app.dial_two); press(app.dial_equal);
    fprintf('SUM=%s\n', strjoin(string(app.screenField.Value), '|'));
catch err
    fprintf('SUM=ERROR %s\n', err.message);
end
end
