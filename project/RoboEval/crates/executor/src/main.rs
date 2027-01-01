use serde_json::{Value, json};
use std::{
    error::Error,
    fs::{self, File},
    io::{self, BufRead, BufReader, Read, Write},
    os::windows::io::{AsRawHandle, FromRawHandle, OwnedHandle},
    path::Path,
    process::{Child, Command, Stdio},
    sync::mpsc,
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
use windows_sys::Win32::System::JobObjects::*;

type Result<T> = std::result::Result<T, Box<dyn Error>>;
const LIMIT: u64 = 65536;

fn bind(child: &Child) -> io::Result<OwnedHandle> {
    // Own the last job handle here. Windows terminates the worker and FFmpeg
    // on supervisor exit. Worker waits for launch until assignment succeeds.
    unsafe {
        let raw = CreateJobObjectW(std::ptr::null(), std::ptr::null());
        if raw.is_null() {
            return Err(io::Error::last_os_error());
        }
        let handle = OwnedHandle::from_raw_handle(raw);
        let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if SetInformationJobObject(
            raw,
            JobObjectExtendedLimitInformation,
            (&info as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION).cast(),
            size_of_val(&info) as u32,
        ) == 0
            || AssignProcessToJobObject(raw, child.as_raw_handle()) == 0
        {
            return Err(io::Error::last_os_error());
        }
        Ok(handle)
    }
}

enum Input {
    Event(Vec<u8>),
    Control(String),
    End,
}

fn send(pipe: &mut impl Write, id: &str, n: u64, kind: &str) -> Result<()> {
    let payload = if kind == "launch" {
        json!({"task":"xl-push-v1","seed":42})
    } else {
        json!({})
    };
    writeln!(
        pipe,
        "{}",
        json!({"v":1,"attempt_id":id,"run_id":id,"command_id":n,"kind":kind,"payload":payload})
    )?;
    pipe.flush()?;
    Ok(())
}

fn supervise(child: &mut Child, out: &Path, id: &str) -> Result<Value> {
    let _guard = bind(child)?;
    let mut pipe = child.stdin.take().ok_or("stdin")?;
    let mut reader = BufReader::new(child.stdout.take().ok_or("stdout")?);
    let (tx, rx) = mpsc::sync_channel(64);
    let commands = tx.clone();
    thread::spawn(move || {
        for line in io::stdin().lock().lines().map_while(|x| x.ok()) {
            let cmd = line.trim();
            if matches!(cmd, "pause" | "resume" | "inspect" | "stop") {
                if commands.send(Input::Control(cmd.into())).is_err() {
                    break;
                }
            } else {
                eprintln!("use pause, resume, inspect or stop")
            }
        }
    });
    thread::spawn(move || {
        loop {
            let mut buf = Vec::new();
            if reader
                .by_ref()
                .take(LIMIT + 1)
                .read_until(b'\n', &mut buf)
                .is_err()
                || buf.last() != Some(&b'\n')
                || buf.len() > LIMIT as usize
            {
                break;
            }
            if tx.send(Input::Event(buf)).is_err() {
                return;
            }
        }
        let _ = tx.send(Input::End);
    });
    let mut log = File::create(out.join("events.jsonl"))?;
    send(&mut pipe, id, 1, "launch")?;
    let mut last = Instant::now();
    let mut stop = None;
    let mut seq = 0u64;
    let mut command = 1u64;
    let mut finished = None;
    loop {
        if last.elapsed() > Duration::from_secs(if seq == 0 { 60 } else { 15 })
            || stop.is_some_and(|t: Instant| t.elapsed() > Duration::from_secs(20))
        {
            return Err("worker timeout".into());
        }
        match rx.recv_timeout(Duration::from_millis(100)) {
            Err(mpsc::RecvTimeoutError::Timeout) => continue,
            Err(_) | Ok(Input::End) => break,
            Ok(Input::Control(cmd)) => {
                if stop.is_some() || finished.is_some() {
                    continue;
                }
                if cmd == "stop" {
                    stop = Some(Instant::now())
                }
                command += 1;
                send(&mut pipe, id, command, &cmd)?;
            }
            Ok(Input::Event(buf)) => {
                let e: Value = serde_json::from_slice(&buf)?;
                seq += 1;
                let kind = e["kind"].as_str().ok_or("missing kind")?;
                if e["v"] != 1
                    || e["attempt_id"] != id
                    || e["run_id"] != id
                    || e["worker_seq"] != seq
                    || finished.is_some()
                    || (seq == 1 && !matches!(kind, "ready" | "error"))
                    || (seq > 1
                        && !matches!(kind, "ack" | "metric" | "heartbeat" | "finished" | "error"))
                {
                    return Err("invalid event order or identity".into());
                }
                log.write_all(&buf)?;
                io::stdout().write_all(&buf)?;
                io::stdout().flush()?;
                last = Instant::now();
                if kind == "finished" {
                    finished = Some(e["payload"].clone())
                }
            }
        }
    }
    let deadline = Instant::now() + Duration::from_secs(5);
    let status = loop {
        if let Some(status) = child.try_wait()? {
            break status;
        }
        if Instant::now() > deadline {
            return Err("exit timeout".into());
        }
        thread::sleep(Duration::from_millis(20));
    };
    if !status.success() {
        return Err(format!("worker {status}").into());
    }
    let manifest: Value = serde_json::from_slice(&fs::read(out.join("manifest.json"))?)?;
    let steps = manifest["steps"].as_u64().ok_or("steps")?;
    if finished.as_ref() != Some(&manifest)
        || manifest["attempt_id"] != id
        || !matches!(
            (manifest["status"].as_str(), steps),
            (Some("completed"), 61) | (Some("stopped"), 0..=60)
        )
    {
        return Err("manifest mismatch".into());
    }
    let artifact = if steps > 0 {
        let bytes = fs::metadata(out.join("push.mp4"))?.len();
        if bytes == 0 || manifest["video"]["frames"] != steps {
            return Err("invalid video".into());
        }
        json!({"path":"push.mp4","bytes":bytes,"frames":steps})
    } else {
        Value::Null
    };
    Ok(json!({"attempt_id":id,"status":manifest["status"],"exit_code":0,"artifact":artifact}))
}

fn main() -> Result<()> {
    let root = std::env::current_dir()?;
    let id = format!(
        "m029-{}-{}",
        SystemTime::now().duration_since(UNIX_EPOCH)?.as_micros(),
        std::process::id()
    );
    let out = root.join("artifacts").join(&id);
    fs::create_dir_all(out.parent().unwrap())?;
    fs::create_dir(&out)?;
    let mut child = Command::new(root.join(".venv/Scripts/python.exe"))
        .args(["-I", "-u", "-m", "roboeval_sim.xl_worker", &id])
        .arg(&out)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(File::create(out.join("worker.log"))?)
        .spawn()?;
    let result = supervise(&mut child, &out, &id);
    let record = match &result {
        Ok(v) => v.clone(),
        Err(err) => {
            let _ = child.kill();
            let status = child.wait()?;
            json!({"attempt_id":id,"status":"failed","reason":err.to_string(),"exit_code":status.code()})
        }
    };
    fs::write(out.join("result.json"), serde_json::to_vec_pretty(&record)?)?;
    eprintln!("{record}");
    result.map(|_| ())
}
