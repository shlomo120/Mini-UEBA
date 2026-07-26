<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Auth;
use App\Core\Request;

final class AuthController extends Controller
{
    public function loginForm(Request $r): void
    {
        if (Auth::check()) {
            $this->redirect('/');
            return;
        }
        $this->view('pages/login', ['error' => null], false);
    }

    public function login(Request $r): void
    {
        $email = (string) $r->input('email', '');
        $password = (string) $r->input('password', '');
        if (Auth::attempt($email, $password)) {
            $this->redirect('/');
            return;
        }
        $this->view('pages/login', ['error' => 'Invalid credentials.'], false);
    }

    public function logout(Request $r): void
    {
        Auth::logout();
        $this->redirect('/login');
    }
}
